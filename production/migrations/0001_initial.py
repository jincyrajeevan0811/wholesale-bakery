from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import core.utils
import production.models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("catalog", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MasterTarget",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("target_pieces", models.PositiveIntegerField(
                    help_text="Pieces per day, e.g. 1500.", validators=[django.core.validators.MinValueValidator(1)],
                )),
                ("effective_from", models.DateField(default=core.utils.today)),
                ("effective_to", models.DateField(blank=True, help_text="Leave blank for an open-ended target.", null=True)),
                ("incentive_per_extra_piece", models.DecimalField(
                    decimal_places=2, default=Decimal("0.00"),
                    help_text="Optional – reserved for future target-based incentives.", max_digits=8,
                    validators=[django.core.validators.MinValueValidator(0)],
                )),
                ("notes", models.CharField(blank=True, max_length=200)),
                ("created_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("master", models.ForeignKey(
                    limit_choices_to={"role": "master"}, on_delete=django.db.models.deletion.PROTECT,
                    related_name="production_targets", to=settings.AUTH_USER_MODEL,
                )),
                ("product", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="targets", to="catalog.product",
                )),
            ],
            options={
                "ordering": ["master__first_name", "-effective_from"],
                "indexes": [models.Index(fields=["master", "product", "effective_from"], name="prod_target_lookup_idx")],
            },
        ),
        migrations.CreateModel(
            name="ProductionLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("production_date", models.DateField(db_index=True, default=core.utils.today)),
                ("shift", models.CharField(
                    choices=[("morning", "Morning"), ("afternoon", "Afternoon"), ("night", "Night")],
                    default="morning", max_length=20,
                )),
                ("batch_no", models.CharField(blank=True, max_length=40, verbose_name="Batch / slip no.")),
                ("quantity_pieces", models.PositiveIntegerField(
                    help_text="Pieces produced in this batch.", validators=[django.core.validators.MinValueValidator(1)],
                )),
                ("proof_image", models.ImageField(
                    blank=True, help_text="Photo of the stack / tray or slip.",
                    upload_to=production.models.proof_upload_path,
                )),
                ("proof_note", models.TextField(blank=True, help_text="Batch / shift note, helpers present, etc.")),
                ("status", models.CharField(
                    choices=[("pending", "Pending"), ("verified", "Verified"), ("rejected", "Rejected")],
                    db_index=True, default="pending", max_length=20,
                )),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.CharField(blank=True, max_length=200)),
                ("target_pieces_snapshot", models.PositiveIntegerField(blank=True, null=True)),
                ("created_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("master", models.ForeignKey(
                    limit_choices_to={"role": "master"}, on_delete=django.db.models.deletion.PROTECT,
                    related_name="production_logs", to=settings.AUTH_USER_MODEL,
                )),
                ("product", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="production_logs", to="catalog.product",
                )),
                ("target", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="logs",
                    to="production.mastertarget",
                )),
                ("verified_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-production_date", "-created_at"],
                "indexes": [models.Index(fields=["production_date", "product", "status"], name="prod_log_day_status_idx")],
            },
        ),
    ]
