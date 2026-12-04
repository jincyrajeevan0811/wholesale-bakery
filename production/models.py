from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from catalog.models import Product, TimeStampedModel
from core.utils import today


class MasterTarget(TimeStampedModel):
    """
    A daily production target for one Master and one product, valid for a
    date range. Targets are *versioned* (effective_from / effective_to) rather
    than edited in place, so historical production and any future
    target-based incentive or salary calculation always sees the target that
    applied on that day.
    """

    master = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="production_targets",
        limit_choices_to={"role": "master"},
    )
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="targets")
    target_pieces = models.PositiveIntegerField(validators=[MinValueValidator(1)], help_text="Pieces per day, e.g. 1500.")
    effective_from = models.DateField(default=today)
    effective_to = models.DateField(null=True, blank=True, help_text="Leave blank for an open-ended target.")
    incentive_per_extra_piece = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(0)],
        help_text="Optional – reserved for future target-based incentives.",
    )
    notes = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["master__first_name", "-effective_from"]
        indexes = [models.Index(fields=["master", "product", "effective_from"], name="prod_target_lookup_idx")]

    def __str__(self):
        return f"{self.master} · {self.product} · {self.target_pieces} pcs/day"

    def clean(self):
        if self.effective_to and self.effective_from and self.effective_to < self.effective_from:
            raise ValidationError({"effective_to": "End date must be on or after the start date."})
        if self.master_id and self.product_id and self.effective_from:
            overlapping = MasterTarget.objects.filter(master_id=self.master_id, product_id=self.product_id).exclude(pk=self.pk)
            end = self.effective_to
            overlapping = overlapping.filter(Q(effective_to__isnull=True) | Q(effective_to__gte=self.effective_from))
            if end:
                overlapping = overlapping.filter(effective_from__lte=end)
            if overlapping.exists():
                raise ValidationError(
                    "This master already has a target for this product in that date range. "
                    "Close the old target (set its end date) before adding a new one."
                )

    @property
    def is_current(self):
        d = today()
        return self.effective_from <= d and (self.effective_to is None or self.effective_to >= d)

    @classmethod
    def active_on(cls, date):
        return cls.objects.filter(effective_from__lte=date).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=date))

    @classmethod
    def for_master_on(cls, master, date, product=None):
        qs = cls.active_on(date).filter(master=master).select_related("product")
        if product is not None:
            return qs.filter(product=product).order_by("-effective_from").first()
        return qs.order_by("product__display_order", "-effective_from")


class ProductionLogQuerySet(models.QuerySet):
    def on(self, date):
        return self.filter(production_date=date)

    def counted(self):
        """Entries that count toward produced stock (everything except rejected)."""
        return self.exclude(status=ProductionLog.Status.REJECTED)

    def verified(self):
        return self.filter(status=ProductionLog.Status.VERIFIED)

    def pending(self):
        return self.filter(status=ProductionLog.Status.PENDING)

    def total_pieces(self):
        return self.aggregate(total=Sum("quantity_pieces"))["total"] or 0


def proof_upload_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    return f"proofs/{instance.production_date:%Y/%m/%d}/master{instance.master_id}-{stamp}.{ext}"


class ProductionLog(TimeStampedModel):
    """
    One production entry by a Master, with proof of genuineness.

    `target_pieces_snapshot` freezes the target that applied when the entry was
    made so future incentive/salary calculations never need to re-derive it.
    """

    class Shift(models.TextChoices):
        MORNING = "morning", "Morning"
        AFTERNOON = "afternoon", "Afternoon"
        NIGHT = "night", "Night"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    master = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="production_logs",
        limit_choices_to={"role": "master"},
    )
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="production_logs")
    production_date = models.DateField(default=today, db_index=True)
    shift = models.CharField(max_length=20, choices=Shift.choices, default=Shift.MORNING)
    batch_no = models.CharField("Batch / slip no.", max_length=40, blank=True)
    quantity_pieces = models.PositiveIntegerField(validators=[MinValueValidator(1)], help_text="Pieces produced in this batch.")

    # Proof of genuineness
    proof_image = models.ImageField(upload_to=proof_upload_path, blank=True, help_text="Photo of the stack / tray or slip.")
    proof_note = models.TextField(blank=True, help_text="Batch / shift note, helpers present, etc.")

    # Verification
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=200, blank=True)

    # Snapshots for future payouts
    target = models.ForeignKey(MasterTarget, on_delete=models.SET_NULL, null=True, blank=True, related_name="logs")
    target_pieces_snapshot = models.PositiveIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    objects = ProductionLogQuerySet.as_manager()

    class Meta:
        ordering = ["-production_date", "-created_at"]
        indexes = [models.Index(fields=["production_date", "product", "status"], name="prod_log_day_status_idx")]

    def __str__(self):
        return f"{self.master} · {self.product} · {self.quantity_pieces} pcs · {self.production_date}"

    def clean(self):
        if not self.proof_image and not (self.proof_note or "").strip():
            raise ValidationError("Attach a proof photo or write a batch/shift note as proof.")

    def save(self, *args, **kwargs):
        if self.master_id and self.product_id and not self.target_id:
            target = MasterTarget.for_master_on(self.master, self.production_date, self.product)
            if target:
                self.target = target
                self.target_pieces_snapshot = target.target_pieces
        super().save(*args, **kwargs)

    def set_status(self, status, user, note=""):
        self.status = status
        self.review_note = note
        if status == self.Status.PENDING:
            self.verified_by, self.verified_at = None, None
        else:
            self.verified_by, self.verified_at = user, timezone.now()
        self.save(update_fields=["status", "review_note", "verified_by", "verified_at", "updated_at"])

    @property
    def is_editable_by_master(self):
        return self.status == self.Status.PENDING and self.production_date == today()

    @property
    def packets_display(self):
        return self.product.format_pieces(self.quantity_pieces)
