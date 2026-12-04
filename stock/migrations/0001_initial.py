from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("catalog", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DailyReconciliation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("date", models.DateField(db_index=True)),
                ("pieces_per_packet", models.PositiveIntegerField(editable=False)),
                ("opening_pieces", models.PositiveIntegerField(default=0, help_text="Carried from the previous closing.")),
                ("produced_pieces", models.PositiveIntegerField(
                    default=0, help_text="Pending + verified production (rejected excluded).",
                )),
                ("produced_verified_pieces", models.PositiveIntegerField(default=0)),
                ("delivered_pieces", models.PositiveIntegerField(default=0)),
                ("delivered_amount", models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=12)),
                ("closing_packets", models.PositiveIntegerField(default=0)),
                ("closing_loose_pieces", models.PositiveIntegerField(default=0)),
                ("closing_pieces", models.PositiveIntegerField(default=0, editable=False)),
                ("damaged_pieces", models.PositiveIntegerField(default=0, help_text="Known damaged / wasted pieces (optional).")),
                ("expected_closing_pieces", models.IntegerField(default=0, editable=False)),
                ("shortage_pieces", models.IntegerField(default=0, editable=False)),
                ("shortage_value", models.DecimalField(decimal_places=2, default=Decimal("0"), editable=False, max_digits=12)),
                ("notes", models.TextField(blank=True)),
                ("product", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="reconciliations", to="catalog.product",
                )),
                ("reconciled_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"ordering": ["-date", "product__display_order"]},
        ),
        migrations.AddConstraint(
            model_name="dailyreconciliation",
            constraint=models.UniqueConstraint(fields=("date", "product"), name="unique_reconciliation_per_day"),
        ),
    ]
