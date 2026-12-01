from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from catalog.models import TimeStampedModel
from core.utils import money, today

POSITIVE = [MinValueValidator(Decimal("0"))]


class PaymentMode(models.TextChoices):
    CASH = "cash", "Cash"
    UPI = "upi", "UPI"
    BANK = "bank", "Bank transfer"
    CHEQUE = "cheque", "Cheque"
    OTHER = "other", "Other"


# =========================================================================== Staff & salary
class StaffSalaryProfile(TimeStampedModel):
    """
    Pay settings for one staff member (masters, delivery boys, helpers…).
    A login account is optional – helpers may not use the app at all.
    """

    class PayCycle(models.TextChoices):
        TEN_DAY = "ten_day", "10-day cycle (1–10, 11–20, 21–end)"
        MONTHLY = "monthly", "Monthly"

    full_name = models.CharField(max_length=120)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="salary_profile"
    )
    designation = models.CharField(max_length=80, blank=True, help_text="e.g. Master, Delivery, Helper, Packing")
    phone = models.CharField(max_length=20, blank=True)
    pay_cycle = models.CharField(max_length=20, choices=PayCycle.choices, default=PayCycle.TEN_DAY)
    monthly_salary = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0"), validators=POSITIVE,
        help_text="Full-month salary. 10-day cycles are prorated by calendar days unless a daily rate is set.",
    )
    daily_rate = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=POSITIVE,
        help_text="Optional. If set, pay = daily rate × payable days (an 11-day cycle pays 11 days).",
    )
    pay_31st_day = models.BooleanField(
        default=True,
        help_text="In 31-day months the last 10-day cycle is 11 days (21–31). Untick to leave the 31st unpaid.",
    )
    auto_deduct_advances = models.BooleanField(default=True, help_text="Suggest deducting outstanding advances on salary runs.")
    joined_on = models.DateField(null=True, blank=True)
    payment_details = models.CharField(max_length=120, blank=True, help_text="UPI ID / bank account (optional).")
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["full_name"]
        verbose_name = "staff salary profile"

    def __str__(self):
        return self.full_name

    def clean(self):
        if not self.monthly_salary and not self.daily_rate:
            raise ValidationError("Enter a monthly salary or a daily rate.")

    @property
    def total_advances(self):
        return self.advances.aggregate(t=Sum("amount"))["t"] or Decimal("0")

    def total_recovered(self, exclude_record=None):
        qs = self.salary_records.all()
        if exclude_record is not None and exclude_record.pk:
            qs = qs.exclude(pk=exclude_record.pk)
        return qs.aggregate(t=Sum("advance_deduction"))["t"] or Decimal("0")

    def outstanding_advance(self, exclude_record=None):
        return money(self.total_advances - self.total_recovered(exclude_record))


class SalaryAdvance(TimeStampedModel):
    staff = models.ForeignKey(StaffSalaryProfile, on_delete=models.PROTECT, related_name="advances")
    date = models.DateField(default=today, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    note = models.CharField("Note / reason", max_length=200)
    payment_mode = models.CharField(max_length=20, choices=PaymentMode.choices, default=PaymentMode.CASH)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self):
        return f"{self.staff} · ₹{self.amount} · {self.date}"


class SalaryRecord(TimeStampedModel):
    """
    One processed pay period for one staff member.

    net_pay = base_amount + bonus − other_deductions − advance_deduction

    While a record is a *draft* the base amount is recalculated from the
    profile on every save; once *paid* the figures are frozen.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PAID = "paid", "Paid"

    staff = models.ForeignKey(StaffSalaryProfile, on_delete=models.PROTECT, related_name="salary_records")
    pay_cycle = models.CharField(max_length=20, choices=StaffSalaryProfile.PayCycle.choices)
    period_start = models.DateField()
    period_end = models.DateField(db_index=True)
    period_days = models.PositiveIntegerField(default=0)
    payable_days = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0"))
    days_in_month = models.PositiveIntegerField(default=0)
    daily_rate_used = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    unpaid_leave_days = models.DecimalField(
        max_digits=4, decimal_places=1, default=Decimal("0"), validators=POSITIVE, help_text="Absent / unpaid days."
    )
    base_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    bonus = models.DecimalField(
        "Bonus / incentive", max_digits=10, decimal_places=2, default=Decimal("0"), validators=POSITIVE
    )
    other_deductions = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"), validators=POSITIVE)
    advance_deduction = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0"), validators=POSITIVE,
        help_text="Amount of outstanding advance recovered from this pay.",
    )
    net_pay = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    calculation_note = models.CharField(max_length=255, blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    paid_on = models.DateField(null=True, blank=True)
    payment_mode = models.CharField(max_length=20, choices=PaymentMode.choices, default=PaymentMode.CASH)
    notes = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-period_end", "staff__full_name"]
        constraints = [models.UniqueConstraint(fields=["staff", "period_start", "period_end"], name="unique_salary_period")]

    def __str__(self):
        return f"{self.staff} · {self.period_start:%d %b}–{self.period_end:%d %b %Y}"

    def recalculate(self):
        from .services import compute_salary

        if self.status == self.Status.DRAFT:
            calc = compute_salary(self.staff, self.period_start, self.period_end, self.unpaid_leave_days)
            self.pay_cycle = self.staff.pay_cycle
            self.period_days = calc.period_days
            self.payable_days = calc.payable_days
            self.days_in_month = calc.days_in_month
            self.daily_rate_used = calc.daily_rate
            self.base_amount = calc.base_amount
            self.calculation_note = "; ".join(calc.notes)[:255]
        self.net_pay = money(self.base_amount + self.bonus - self.other_deductions - self.advance_deduction)

    def clean(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValidationError("Period end must be after the start.")
        if self.staff_id and self.advance_deduction:
            outstanding = self.staff.outstanding_advance(exclude_record=self)
            if self.advance_deduction > outstanding:
                raise ValidationError({"advance_deduction": f"Only ₹{outstanding} of advances is outstanding."})
        if self.staff_id and self.period_start:
            self.recalculate()
            if self.net_pay < 0:
                raise ValidationError("Deductions exceed the gross pay – reduce the advance or other deductions.")

    def save(self, *args, **kwargs):
        self.recalculate()
        if self.status == self.Status.PAID and not self.paid_on:
            self.paid_on = today()
        super().save(*args, **kwargs)

    @property
    def gross_pay(self):
        return money(self.base_amount + self.bonus)

    @property
    def is_eleven_day_cycle(self):
        return self.pay_cycle == StaffSalaryProfile.PayCycle.TEN_DAY and self.period_days == 11


# =========================================================================== Raw materials
class RawMaterial(TimeStampedModel):
    class Unit(models.TextChoices):
        KG = "kg", "kg"
        LITRE = "litre", "litre"
        BAG = "bag", "bag"
        PACKET = "packet", "packet"
        TIN = "tin", "tin"
        PIECE = "piece", "piece"

    name = models.CharField(max_length=80, unique=True)
    unit = models.CharField(max_length=10, choices=Unit.choices, default=Unit.KG)
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class RawMaterialStockEntry(TimeStampedModel):
    """Inward stock of flour (maida), oil, sugar, salt, packing covers…"""

    material = models.ForeignKey(RawMaterial, on_delete=models.PROTECT, related_name="entries")
    date = models.DateField(default=today, db_index=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    unit = models.CharField(max_length=10, choices=RawMaterial.Unit.choices, blank=True)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=POSITIVE)
    total_cost = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, validators=POSITIVE,
        help_text="Leave blank to calculate from quantity × unit cost.",
    )
    supplier = models.CharField(max_length=120, blank=True)
    invoice_no = models.CharField(max_length=60, blank=True)
    payment_mode = models.CharField(max_length=20, choices=PaymentMode.choices, default=PaymentMode.CASH)
    notes = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "raw material stock entry"
        verbose_name_plural = "raw material stock entries"

    def __str__(self):
        return f"{self.material} {self.quantity} {self.unit} · {self.date}"

    def save(self, *args, **kwargs):
        if not self.unit and self.material_id:
            self.unit = self.material.unit
        if self.total_cost is None and self.unit_cost is not None:
            self.total_cost = money(self.quantity * self.unit_cost)
        if self.unit_cost is None and self.total_cost and self.quantity:
            self.unit_cost = money(self.total_cost / self.quantity)
        super().save(*args, **kwargs)


# =========================================================================== Vehicles & expenses
class Vehicle(TimeStampedModel):
    class FuelType(models.TextChoices):
        PETROL = "petrol", "Petrol"
        CNG = "cng", "CNG"
        DIESEL = "diesel", "Diesel"
        ELECTRIC = "electric", "Electric"

    name = models.CharField(max_length=80, help_text="e.g. Ape Auto, Activa, Tata Ace")
    registration_no = models.CharField(max_length=20, unique=True)
    fuel_type = models.CharField(max_length=10, choices=FuelType.choices, default=FuelType.PETROL)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.registration_no})"


class ExpenseEntry(TimeStampedModel):
    """
    Vehicle & operational expenses – kept separate from raw material purchases.
    """

    class Category(models.TextChoices):
        FUEL_PETROL = "fuel_petrol", "Fuel – Petrol"
        FUEL_CNG = "fuel_cng", "Fuel – CNG"
        FUEL_DIESEL = "fuel_diesel", "Fuel – Diesel"
        VEHICLE_SERVICE = "vehicle_service", "Vehicle – Servicing"
        VEHICLE_REPAIR = "vehicle_repair", "Vehicle – Repair"
        VEHICLE_OTHER = "vehicle_other", "Vehicle – Insurance / tyres / other"
        RENT = "rent", "Rent"
        ELECTRICITY = "electricity", "Electricity"
        GAS = "gas", "Cooking gas / LPG"
        PACKAGING = "packaging", "Packaging"
        MAINTENANCE = "maintenance", "Machine / premises maintenance"
        OTHER = "other", "Other operational"

    GROUPS = {
        "fuel": ("fuel_petrol", "fuel_cng", "fuel_diesel"),
        "vehicle": ("vehicle_service", "vehicle_repair", "vehicle_other"),
        "operational": ("rent", "electricity", "gas", "packaging", "maintenance", "other"),
    }
    GROUP_LABELS = {"fuel": "Fuel", "vehicle": "Vehicle maintenance", "operational": "Other operational"}

    date = models.DateField(default=today, db_index=True)
    category = models.CharField(max_length=30, choices=Category.choices, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, null=True, blank=True, related_name="expenses")
    reference = models.CharField("Vehicle / reference note", max_length=120, blank=True)
    description = models.CharField(max_length=200, blank=True)
    odometer_km = models.PositiveIntegerField(null=True, blank=True)
    paid_to = models.CharField(max_length=120, blank=True)
    payment_mode = models.CharField(max_length=20, choices=PaymentMode.choices, default=PaymentMode.CASH)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "expense entry"
        verbose_name_plural = "expense entries"

    def __str__(self):
        return f"{self.get_category_display()} · ₹{self.amount} · {self.date}"

    @property
    def group(self):
        for group, cats in self.GROUPS.items():
            if self.category in cats:
                return group
        return "operational"

    @property
    def group_label(self):
        return self.GROUP_LABELS[self.group]

    def clean(self):
        if self.group in ("fuel", "vehicle") and not self.vehicle_id and not self.reference:
            raise ValidationError({"vehicle": "Select the vehicle or add a vehicle/reference note."})


class IncomeEntry(TimeStampedModel):
    """Inflows other than delivery sales (scrap sale, counter sales, refunds…)."""

    class Source(models.TextChoices):
        COUNTER_SALE = "counter_sale", "Counter / retail sale"
        SCRAP = "scrap", "Scrap / waste sale"
        REFUND = "refund", "Refund / rebate"
        OTHER = "other", "Other income"

    date = models.DateField(default=today, db_index=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.OTHER)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    description = models.CharField(max_length=200, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "income entry"
        verbose_name_plural = "income entries"

    def __str__(self):
        return f"{self.get_source_display()} · ₹{self.amount}"
