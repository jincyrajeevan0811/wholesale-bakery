from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import core.utils

PAYMENT_MODES = [("cash", "Cash"), ("upi", "UPI"), ("bank", "Bank transfer"), ("cheque", "Cheque"), ("other", "Other")]
PAY_CYCLES = [("ten_day", "10-day cycle (1–10, 11–20, 21–end)"), ("monthly", "Monthly")]
UNITS = [("kg", "kg"), ("litre", "litre"), ("bag", "bag"), ("packet", "packet"), ("tin", "tin"), ("piece", "piece")]


def positive():
    return [django.core.validators.MinValueValidator(Decimal("0"))]


def at_least_one_paisa():
    return [django.core.validators.MinValueValidator(Decimal("0.01"))]


def stamps():
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("created_at", models.DateTimeField(auto_now_add=True)),
        ("updated_at", models.DateTimeField(auto_now=True)),
    ]


def recorded_by():
    return ("recorded_by", models.ForeignKey(
        blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL,
    ))


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="StaffSalaryProfile",
            fields=stamps() + [
                ("full_name", models.CharField(max_length=120)),
                ("designation", models.CharField(blank=True, help_text="e.g. Master, Delivery, Helper, Packing", max_length=80)),
                ("phone", models.CharField(blank=True, max_length=20)),
                ("pay_cycle", models.CharField(choices=PAY_CYCLES, default="ten_day", max_length=20)),
                ("monthly_salary", models.DecimalField(
                    decimal_places=2, default=Decimal("0"), max_digits=10, validators=positive(),
                    help_text="Full-month salary. 10-day cycles are prorated by calendar days unless a daily rate is set.",
                )),
                ("daily_rate", models.DecimalField(
                    blank=True, decimal_places=2, max_digits=10, null=True, validators=positive(),
                    help_text="Optional. If set, pay = daily rate × payable days (an 11-day cycle pays 11 days).",
                )),
                ("pay_31st_day", models.BooleanField(
                    default=True,
                    help_text="In 31-day months the last 10-day cycle is 11 days (21–31). Untick to leave the 31st unpaid.",
                )),
                ("auto_deduct_advances", models.BooleanField(
                    default=True, help_text="Suggest deducting outstanding advances on salary runs.",
                )),
                ("joined_on", models.DateField(blank=True, null=True)),
                ("payment_details", models.CharField(blank=True, help_text="UPI ID / bank account (optional).", max_length=120)),
                ("notes", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("user", models.OneToOneField(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="salary_profile",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"verbose_name": "staff salary profile", "ordering": ["full_name"]},
        ),
        migrations.CreateModel(
            name="SalaryAdvance",
            fields=stamps() + [
                ("date", models.DateField(db_index=True, default=core.utils.today)),
                ("amount", models.DecimalField(decimal_places=2, max_digits=10, validators=at_least_one_paisa())),
                ("note", models.CharField(max_length=200, verbose_name="Note / reason")),
                ("payment_mode", models.CharField(choices=PAYMENT_MODES, default="cash", max_length=20)),
                recorded_by(),
                ("staff", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="advances", to="finance.staffsalaryprofile",
                )),
            ],
            options={"ordering": ["-date", "-created_at"]},
        ),
        migrations.CreateModel(
            name="SalaryRecord",
            fields=stamps() + [
                ("pay_cycle", models.CharField(choices=PAY_CYCLES, max_length=20)),
                ("period_start", models.DateField()),
                ("period_end", models.DateField(db_index=True)),
                ("period_days", models.PositiveIntegerField(default=0)),
                ("payable_days", models.DecimalField(decimal_places=1, default=Decimal("0"), max_digits=5)),
                ("days_in_month", models.PositiveIntegerField(default=0)),
                ("daily_rate_used", models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=10)),
                ("unpaid_leave_days", models.DecimalField(
                    decimal_places=1, default=Decimal("0"), help_text="Absent / unpaid days.", max_digits=4,
                    validators=positive(),
                )),
                ("base_amount", models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=10)),
                ("bonus", models.DecimalField(
                    decimal_places=2, default=Decimal("0"), max_digits=10, validators=positive(),
                    verbose_name="Bonus / incentive",
                )),
                ("other_deductions", models.DecimalField(
                    decimal_places=2, default=Decimal("0"), max_digits=10, validators=positive(),
                )),
                ("advance_deduction", models.DecimalField(
                    decimal_places=2, default=Decimal("0"), max_digits=10, validators=positive(),
                    help_text="Amount of outstanding advance recovered from this pay.",
                )),
                ("net_pay", models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=10)),
                ("calculation_note", models.CharField(blank=True, max_length=255)),
                ("status", models.CharField(
                    choices=[("draft", "Draft"), ("paid", "Paid")], db_index=True, default="draft", max_length=10,
                )),
                ("paid_on", models.DateField(blank=True, null=True)),
                ("payment_mode", models.CharField(choices=PAYMENT_MODES, default="cash", max_length=20)),
                ("notes", models.CharField(blank=True, max_length=200)),
                ("created_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("staff", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="salary_records",
                    to="finance.staffsalaryprofile",
                )),
            ],
            options={"ordering": ["-period_end", "staff__full_name"]},
        ),
        migrations.AddConstraint(
            model_name="salaryrecord",
            constraint=models.UniqueConstraint(fields=("staff", "period_start", "period_end"), name="unique_salary_period"),
        ),
        migrations.CreateModel(
            name="RawMaterial",
            fields=stamps() + [
                ("name", models.CharField(max_length=80, unique=True)),
                ("unit", models.CharField(choices=UNITS, default="kg", max_length=10)),
                ("is_active", models.BooleanField(default=True)),
                ("notes", models.CharField(blank=True, max_length=200)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="RawMaterialStockEntry",
            fields=stamps() + [
                ("date", models.DateField(db_index=True, default=core.utils.today)),
                ("quantity", models.DecimalField(decimal_places=2, max_digits=10, validators=at_least_one_paisa())),
                ("unit", models.CharField(blank=True, choices=UNITS, max_length=10)),
                ("unit_cost", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, validators=positive())),
                ("total_cost", models.DecimalField(
                    blank=True, decimal_places=2, max_digits=12, null=True, validators=positive(),
                    help_text="Leave blank to calculate from quantity × unit cost.",
                )),
                ("supplier", models.CharField(blank=True, max_length=120)),
                ("invoice_no", models.CharField(blank=True, max_length=60)),
                ("payment_mode", models.CharField(choices=PAYMENT_MODES, default="cash", max_length=20)),
                ("notes", models.CharField(blank=True, max_length=200)),
                ("material", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="entries", to="finance.rawmaterial",
                )),
                recorded_by(),
            ],
            options={
                "verbose_name": "raw material stock entry",
                "verbose_name_plural": "raw material stock entries",
                "ordering": ["-date", "-created_at"],
            },
        ),
        migrations.CreateModel(
            name="Vehicle",
            fields=stamps() + [
                ("name", models.CharField(help_text="e.g. Ape Auto, Activa, Tata Ace", max_length=80)),
                ("registration_no", models.CharField(max_length=20, unique=True)),
                ("fuel_type", models.CharField(
                    choices=[("petrol", "Petrol"), ("cng", "CNG"), ("diesel", "Diesel"), ("electric", "Electric")],
                    default="petrol", max_length=10,
                )),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="ExpenseEntry",
            fields=stamps() + [
                ("date", models.DateField(db_index=True, default=core.utils.today)),
                ("category", models.CharField(
                    choices=[
                        ("fuel_petrol", "Fuel – Petrol"), ("fuel_cng", "Fuel – CNG"), ("fuel_diesel", "Fuel – Diesel"),
                        ("vehicle_service", "Vehicle – Servicing"), ("vehicle_repair", "Vehicle – Repair"),
                        ("vehicle_other", "Vehicle – Insurance / tyres / other"), ("rent", "Rent"),
                        ("electricity", "Electricity"), ("gas", "Cooking gas / LPG"), ("packaging", "Packaging"),
                        ("maintenance", "Machine / premises maintenance"), ("other", "Other operational"),
                    ],
                    db_index=True, max_length=30,
                )),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12, validators=at_least_one_paisa())),
                ("reference", models.CharField(blank=True, max_length=120, verbose_name="Vehicle / reference note")),
                ("description", models.CharField(blank=True, max_length=200)),
                ("odometer_km", models.PositiveIntegerField(blank=True, null=True)),
                ("paid_to", models.CharField(blank=True, max_length=120)),
                ("payment_mode", models.CharField(choices=PAYMENT_MODES, default="cash", max_length=20)),
                recorded_by(),
                ("vehicle", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="expenses",
                    to="finance.vehicle",
                )),
            ],
            options={
                "verbose_name": "expense entry",
                "verbose_name_plural": "expense entries",
                "ordering": ["-date", "-created_at"],
            },
        ),
        migrations.CreateModel(
            name="IncomeEntry",
            fields=stamps() + [
                ("date", models.DateField(db_index=True, default=core.utils.today)),
                ("source", models.CharField(
                    choices=[
                        ("counter_sale", "Counter / retail sale"), ("scrap", "Scrap / waste sale"),
                        ("refund", "Refund / rebate"), ("other", "Other income"),
                    ],
                    default="other", max_length=20,
                )),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12, validators=at_least_one_paisa())),
                ("description", models.CharField(blank=True, max_length=200)),
                recorded_by(),
            ],
            options={
                "verbose_name": "income entry",
                "verbose_name_plural": "income entries",
                "ordering": ["-date", "-created_at"],
            },
        ),
    ]
