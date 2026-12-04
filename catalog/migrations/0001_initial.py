from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Product",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=80, unique=True)),
                ("code", models.SlugField(blank=True, help_text="Short code, e.g. rumali-roti.", max_length=40, unique=True)),
                ("description", models.CharField(blank=True, max_length=200)),
                ("pieces_per_packet", models.PositiveIntegerField(
                    default=25, help_text="How many pieces are in one packet.",
                    validators=[django.core.validators.MinValueValidator(1)],
                )),
                ("price_per_packet", models.DecimalField(
                    decimal_places=2, default=Decimal("0.00"), help_text="Wholesale rate for one packet.", max_digits=10,
                    validators=[django.core.validators.MinValueValidator(0)],
                )),
                ("price_per_piece", models.DecimalField(
                    blank=True, decimal_places=2, help_text="Rate for loose pieces. Leave blank to derive from the packet rate.",
                    max_digits=10, null=True, validators=[django.core.validators.MinValueValidator(0)],
                )),
                ("is_default", models.BooleanField(default=False, help_text="Pre-selected on the delivery screen.")),
                ("is_active", models.BooleanField(default=True)),
                ("display_order", models.PositiveIntegerField(default=0)),
            ],
            options={"ordering": ["display_order", "name"]},
        ),
        migrations.CreateModel(
            name="Shop",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=120)),
                ("owner_name", models.CharField(blank=True, max_length=120)),
                ("route", models.CharField(blank=True, db_index=True, help_text="Delivery route, e.g. Route A / Morning.", max_length=80)),
                ("area", models.CharField(blank=True, max_length=120)),
                ("address", models.TextField(blank=True)),
                ("whatsapp_group_name", models.CharField(blank=True, max_length=120)),
                ("whatsapp_group_link", models.URLField(blank=True, help_text="Invite link, e.g. https://chat.whatsapp.com/…")),
                ("whatsapp_group_id", models.CharField(
                    blank=True, help_text="Group ID used by your WhatsApp gateway (for automated sending).", max_length=120,
                )),
                ("send_bill_to_group", models.BooleanField(default=True, help_text="Send the nightly bill to the WhatsApp group.")),
                ("send_bill_to_phones", models.BooleanField(default=True, help_text="Send the nightly bill to billing contacts.")),
                ("auto_billing", models.BooleanField(default=True, help_text="Include this shop in the automatic 1:00 AM billing.")),
                ("notes", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={"ordering": ["route", "name"]},
        ),
        migrations.CreateModel(
            name="ShopContact",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(blank=True, max_length=80)),
                ("phone", models.CharField(max_length=20, validators=[django.core.validators.RegexValidator(
                    message="Enter a valid phone number, e.g. +91 98765 43210.", regex="^\\+?[0-9][0-9\\s\\-]{6,18}$",
                )])),
                ("is_whatsapp", models.BooleanField(default=True)),
                ("receives_bill", models.BooleanField(default=True)),
                ("shop", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="contacts", to="catalog.shop")),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.AddConstraint(
            model_name="shop",
            constraint=models.UniqueConstraint(fields=("name", "area"), name="unique_shop_name_area"),
        ),
        migrations.AddConstraint(
            model_name="shopcontact",
            constraint=models.UniqueConstraint(fields=("shop", "phone"), name="unique_shop_phone"),
        ),
    ]
