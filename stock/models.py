from decimal import Decimal

from django.conf import settings
from django.db import models

from catalog.models import Product, TimeStampedModel
from core.utils import money


class DailyReconciliation(TimeStampedModel):
    """
    Nightly stock closing for one product on one day.

    All quantities are stored in pieces.

        expected_closing = opening + produced − delivered
        actual_closing   = closing_packets × pieces_per_packet + closing_loose_pieces
        shortage         = expected_closing − actual_closing − damaged

    i.e.  shortage = (opening + produced) − (delivered + closing + damaged)

    A positive shortage means pieces are missing; a negative value is a surplus.
    """

    date = models.DateField(db_index=True)
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="reconciliations")
    pieces_per_packet = models.PositiveIntegerField(editable=False)

    opening_pieces = models.PositiveIntegerField(default=0, help_text="Carried from the previous closing.")
    produced_pieces = models.PositiveIntegerField(default=0, help_text="Pending + verified production (rejected excluded).")
    produced_verified_pieces = models.PositiveIntegerField(default=0)
    delivered_pieces = models.PositiveIntegerField(default=0)
    delivered_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    closing_packets = models.PositiveIntegerField(default=0)
    closing_loose_pieces = models.PositiveIntegerField(default=0)
    closing_pieces = models.PositiveIntegerField(default=0, editable=False)
    damaged_pieces = models.PositiveIntegerField(default=0, help_text="Known damaged / wasted pieces (optional).")

    expected_closing_pieces = models.IntegerField(default=0, editable=False)
    shortage_pieces = models.IntegerField(default=0, editable=False)
    shortage_value = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"), editable=False)

    notes = models.TextField(blank=True)
    reconciled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-date", "product__display_order"]
        constraints = [models.UniqueConstraint(fields=["date", "product"], name="unique_reconciliation_per_day")]

    def __str__(self):
        return f"{self.product} · {self.date}"

    # -- sources --------------------------------------------------------------
    @classmethod
    def previous_closing(cls, product, date):
        prev = cls.objects.filter(product=product, date__lt=date).order_by("-date").first()
        return prev.closing_pieces if prev else 0

    def pull_live_totals(self):
        """Refresh produced / delivered figures from Master and Delivery logs."""
        from delivery.models import DeliveryLog
        from production.services import produced_pieces

        production = produced_pieces(self.product, self.date)
        self.produced_pieces = production["produced"]
        self.produced_verified_pieces = production["verified"]
        deliveries = DeliveryLog.objects.valid().on(self.date).filter(product=self.product).totals()
        self.delivered_pieces = deliveries["pieces"] or 0
        self.delivered_amount = deliveries["amount"] or Decimal("0")

    def calculate(self):
        if not self.pieces_per_packet:
            self.pieces_per_packet = self.product.pieces_per_packet
        self.closing_pieces = self.closing_packets * self.pieces_per_packet + self.closing_loose_pieces
        self.expected_closing_pieces = self.opening_pieces + self.produced_pieces - self.delivered_pieces
        self.shortage_pieces = self.expected_closing_pieces - self.closing_pieces - self.damaged_pieces
        self.shortage_value = money(Decimal(self.shortage_pieces) * self.product.effective_piece_price)

    def save(self, *args, **kwargs):
        self.calculate()
        super().save(*args, **kwargs)

    # -- presentation ---------------------------------------------------------
    @property
    def available_pieces(self):
        return self.opening_pieces + self.produced_pieces

    @property
    def status(self):
        if self.shortage_pieces > 0:
            return "shortage"
        if self.shortage_pieces < 0:
            return "surplus"
        return "balanced"

    @property
    def status_label(self):
        return {"shortage": "Shortage", "surplus": "Surplus", "balanced": "Balanced"}[self.status]

    @property
    def shortage_abs(self):
        return abs(self.shortage_pieces)
