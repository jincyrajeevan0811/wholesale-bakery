from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import core.utils


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("catalog", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("delivery_date", models.DateField(db_index=True, default=core.utils.today)),
                ("packets", models.PositiveIntegerField(default=0)),
                ("loose_pieces", models.PositiveIntegerField(default=0)),
                ("total_pieces", models.PositiveIntegerField(default=0, editable=False)),
                ("pieces_per_packet", models.PositiveIntegerField(default=0, editable=False)),
                ("rate_per_packet", models.DecimalField(decimal_places=2, default=Decimal("0"), editable=False, max_digits=10)),
                ("rate_per_piece", models.DecimalField(decimal_places=2, default=Decimal("0"), editable=False, max_digits=10)),
                ("amount", models.DecimalField(decimal_places=2, default=Decimal("0"), editable=False, max_digits=12)),
                ("note", models.CharField(blank=True, max_length=200)),
                ("is_void", models.BooleanField(default=False)),
                ("void_reason", models.CharField(blank=True, max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("delivery_boy", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="deliveries", to=settings.AUTH_USER_MODEL,
                )),
                ("product", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="deliveries", to="catalog.product",
                )),
                ("shop", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name="deliveries", to="catalog.shop",
                )),
                ("updated_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["delivery_date", "shop"], name="deliv_day_shop_idx"),
                    models.Index(fields=["delivery_date", "product"], name="deliv_day_product_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="DeliveryChange",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(
                    choices=[("created", "Created"), ("updated", "Updated"), ("voided", "Voided")], max_length=20,
                )),
                ("changed_at", models.DateTimeField(auto_now_add=True)),
                ("before", models.JSONField(blank=True, default=dict)),
                ("after", models.JSONField(blank=True, default=dict)),
                ("reason", models.CharField(blank=True, max_length=200)),
                ("changed_by", models.ForeignKey(
                    null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL,
                )),
                ("log", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="changes", to="delivery.deliverylog",
                )),
            ],
            options={"ordering": ["changed_at"]},
        ),
    ]
