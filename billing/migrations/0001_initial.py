from decimal import Decimal

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("catalog", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="ShopBill",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("bill_date", models.DateField(db_index=True)),
                ("bill_no", models.CharField(max_length=40, unique=True)),
                ("delivery_count", models.PositiveIntegerField(default=0)),
                ("total_packets", models.PositiveIntegerField(default=0)),
                ("total_loose_pieces", models.PositiveIntegerField(default=0)),
                ("total_pieces", models.PositiveIntegerField(default=0)),
                ("total_amount", models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=12)),
                ("message_text", models.TextField(blank=True)),
                ("status", models.CharField(
                    choices=[
                        ("generated", "Generated"), ("sent", "Sent"), ("partial", "Partially sent"),
                        ("logged", "Logged (no gateway)"), ("failed", "Failed"), ("no_recipient", "No recipient"),
                    ],
                    db_index=True, default="generated", max_length=20,
                )),
                ("last_dispatched_at", models.DateTimeField(blank=True, null=True)),
                ("shop", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="bills", to="catalog.shop")),
            ],
            options={"ordering": ["-bill_date", "shop__name"]},
        ),
        migrations.CreateModel(
            name="BillDispatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("channel", models.CharField(
                    choices=[("whatsapp_group", "WhatsApp group"), ("whatsapp_phone", "WhatsApp number"), ("sms", "SMS")],
                    max_length=20,
                )),
                ("recipient", models.CharField(max_length=160)),
                ("backend", models.CharField(max_length=40)),
                ("status", models.CharField(
                    choices=[("sent", "Sent"), ("logged", "Logged only"), ("failed", "Failed"), ("skipped", "Skipped")],
                    max_length=20,
                )),
                ("detail", models.TextField(blank=True)),
                ("attempted_at", models.DateTimeField(auto_now_add=True)),
                ("bill", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="dispatches", to="billing.shopbill",
                )),
            ],
            options={"ordering": ["-attempted_at"]},
        ),
        migrations.CreateModel(
            name="ShopBillLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("delivery_count", models.PositiveIntegerField(default=0)),
                ("packets", models.PositiveIntegerField(default=0)),
                ("loose_pieces", models.PositiveIntegerField(default=0)),
                ("total_pieces", models.PositiveIntegerField(default=0)),
                ("amount", models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=12)),
                ("bill", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lines", to="billing.shopbill")),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="catalog.product")),
            ],
            options={"ordering": ["product__display_order", "product__name"]},
        ),
        migrations.AddConstraint(
            model_name="shopbill",
            constraint=models.UniqueConstraint(fields=("shop", "bill_date"), name="unique_bill_per_shop_day"),
        ),
    ]
