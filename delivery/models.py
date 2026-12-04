from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, Sum

from catalog.models import Product, Shop
from core.utils import money, today


class DeliveryLogQuerySet(models.QuerySet):
    def valid(self):
        """Exclude voided entries – they never count toward stock or bills."""
        return self.filter(is_void=False)

    def on(self, date):
        return self.filter(delivery_date=date)

    def totals(self):
        return self.aggregate(
            drops=Count("id"), packets=Sum("packets"), loose=Sum("loose_pieces"),
            pieces=Sum("total_pieces"), amount=Sum("amount"),
        )

    def per_shop(self):
        return (
            self.values("shop_id", "shop__name", "shop__area", "shop__route")
            .annotate(drops=Count("id"), packets=Sum("packets"), loose=Sum("loose_pieces"),
                      pieces=Sum("total_pieces"), amount=Sum("amount"))
            .order_by("shop__route", "shop__name")
        )

    def per_product(self):
        return (
            self.values("product_id", "product__name", "product__pieces_per_packet")
            .annotate(drops=Count("id"), packets=Sum("packets"), loose=Sum("loose_pieces"),
                      pieces=Sum("total_pieces"), amount=Sum("amount"))
            .order_by("product__display_order", "product__name")
        )


class DeliveryLog(models.Model):
    """
    A single drop at a shop. Multiple drops per shop per day are expected
    (e.g. 2 packets at 7:00 AM and 2 more at 4:00 PM).

    Packet size and rates are *snapshotted* at entry time so later price or
    packet-size changes never rewrite history or old bills.
    `created_at` / `updated_at` are timezone-aware and shown to the second
    for CCTV verification.
    """

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name="deliveries")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="deliveries")
    delivery_boy = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="deliveries")
    delivery_date = models.DateField(default=today, db_index=True)

    packets = models.PositiveIntegerField(default=0)
    loose_pieces = models.PositiveIntegerField(default=0)
    total_pieces = models.PositiveIntegerField(default=0, editable=False)

    pieces_per_packet = models.PositiveIntegerField(editable=False, default=0)
    rate_per_packet = models.DecimalField(max_digits=10, decimal_places=2, editable=False, default=Decimal("0"))
    rate_per_piece = models.DecimalField(max_digits=10, decimal_places=2, editable=False, default=Decimal("0"))
    amount = models.DecimalField(max_digits=12, decimal_places=2, editable=False, default=Decimal("0"))

    note = models.CharField(max_length=200, blank=True)

    is_void = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=200, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    objects = DeliveryLogQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["delivery_date", "shop"], name="deliv_day_shop_idx"),
            models.Index(fields=["delivery_date", "product"], name="deliv_day_product_idx"),
        ]

    def __str__(self):
        return f"{self.shop} · {self.display_quantity} · {self.created_at:%d %b %H:%M}" if self.created_at else str(self.shop)

    def clean(self):
        if not (self.packets or self.loose_pieces):
            raise ValidationError("Enter packets and/or loose pieces delivered.")

    def apply_product_snapshot(self):
        product = self.product
        self.pieces_per_packet = product.pieces_per_packet
        self.rate_per_packet = product.effective_packet_price
        self.rate_per_piece = product.effective_piece_price

    def recalculate(self):
        if not self.pieces_per_packet:
            self.apply_product_snapshot()
        self.total_pieces = self.packets * self.pieces_per_packet + self.loose_pieces
        self.amount = money(Decimal(self.packets) * self.rate_per_packet + Decimal(self.loose_pieces) * self.rate_per_piece)

    def save(self, *args, **kwargs):
        if self.pk:
            previous_product = DeliveryLog.objects.filter(pk=self.pk).values_list("product_id", flat=True).first()
            if previous_product != self.product_id:
                self.apply_product_snapshot()
        else:
            self.apply_product_snapshot()
        self.recalculate()
        super().save(*args, **kwargs)

    # -- presentation ---------------------------------------------------------
    @property
    def display_quantity(self):
        parts = []
        if self.packets:
            parts.append(f"{self.packets} pkt")
        if self.loose_pieces:
            parts.append(f"{self.loose_pieces} pcs")
        return " + ".join(parts) or "0"

    @property
    def was_edited(self):
        return self.updated_at and self.created_at and (self.updated_at - self.created_at).total_seconds() > 2

    @property
    def is_editable_today(self):
        return self.delivery_date == today() and not self.is_void

    def snapshot(self):
        return {
            "shop": str(self.shop), "product": str(self.product), "packets": self.packets,
            "loose_pieces": self.loose_pieces, "total_pieces": self.total_pieces,
            "amount": str(self.amount), "note": self.note, "is_void": self.is_void,
        }


class DeliveryChange(models.Model):
    """Audit trail of every create / edit / void for dispute resolution."""

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        VOIDED = "voided", "Voided"

    log = models.ForeignKey(DeliveryLog, on_delete=models.CASCADE, related_name="changes")
    action = models.CharField(max_length=20, choices=Action.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    changed_at = models.DateTimeField(auto_now_add=True)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["changed_at"]

    def __str__(self):
        return f"{self.get_action_display()} #{self.log_id} at {self.changed_at:%d %b %H:%M:%S}"

    @property
    def diff(self):
        keys = ["shop", "product", "packets", "loose_pieces", "total_pieces", "amount", "note", "is_void"]
        return [(k, self.before.get(k), self.after.get(k)) for k in keys if self.before.get(k) != self.after.get(k)]
