from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models, transaction
from django.utils.text import slugify

from core.utils import money

phone_validator = RegexValidator(
    regex=r"^\+?[0-9][0-9\s\-]{6,18}$",
    message="Enter a valid phone number, e.g. +91 98765 43210.",
)


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ProductQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class Product(TimeStampedModel):
    """
    A bread product sold in packets (e.g. Rumali Roti = 25 pieces/packet).

    All stock and production maths is done in *pieces*; packets are only a
    presentation/entry convenience converted with `pieces_per_packet`.
    """

    name = models.CharField(max_length=80, unique=True)
    code = models.SlugField(max_length=40, unique=True, blank=True, help_text="Short code, e.g. rumali-roti.")
    description = models.CharField(max_length=200, blank=True)
    pieces_per_packet = models.PositiveIntegerField(
        default=25, validators=[MinValueValidator(1)], help_text="How many pieces are in one packet."
    )
    price_per_packet = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00"), validators=[MinValueValidator(0)],
        help_text="Wholesale rate for one packet.",
    )
    price_per_piece = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        help_text="Rate for loose pieces. Leave blank to derive from the packet rate.",
    )
    is_default = models.BooleanField(default=False, help_text="Pre-selected on the delivery screen.")
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self):
        return self.name

    # -- validation / persistence -------------------------------------------------
    def clean(self):
        if not self.price_per_packet and not self.price_per_piece:
            raise ValidationError("Set at least a packet rate or a piece rate.")

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = slugify(self.name)[:40]
        with transaction.atomic():
            super().save(*args, **kwargs)
            if self.is_default:
                Product.objects.exclude(pk=self.pk).filter(is_default=True).update(is_default=False)

    @classmethod
    def get_default(cls):
        return cls.objects.active().filter(is_default=True).first() or cls.objects.active().first()

    # -- packet <-> piece maths -----------------------------------------------
    def to_pieces(self, packets=0, loose_pieces=0):
        """10 packets × 25 + 10 loose = 260 pieces."""
        return int(packets or 0) * self.pieces_per_packet + int(loose_pieces or 0)

    def split_pieces(self, total_pieces):
        """260 pieces -> (10 packets, 10 loose)."""
        total_pieces = int(total_pieces or 0)
        sign = -1 if total_pieces < 0 else 1
        packets, loose = divmod(abs(total_pieces), self.pieces_per_packet)
        return sign * packets, sign * loose

    def format_pieces(self, total_pieces):
        packets, loose = self.split_pieces(total_pieces)
        return f"{packets} pkt + {loose} pcs" if loose else f"{packets} pkt"

    # -- pricing ---------------------------------------------------------------
    @property
    def effective_piece_price(self):
        if self.price_per_piece is not None:
            return money(self.price_per_piece)
        return money(Decimal(self.price_per_packet) / Decimal(self.pieces_per_packet))

    @property
    def effective_packet_price(self):
        if self.price_per_packet:
            return money(self.price_per_packet)
        return money(self.effective_piece_price * self.pieces_per_packet)

    def price_for(self, packets=0, loose_pieces=0):
        return money(
            Decimal(int(packets or 0)) * self.effective_packet_price
            + Decimal(int(loose_pieces or 0)) * self.effective_piece_price
        )


class ShopQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)


class Shop(TimeStampedModel):
    """A wholesale customer (hotel, juice shop, restaurant…)."""

    name = models.CharField(max_length=120)
    owner_name = models.CharField(max_length=120, blank=True)
    route = models.CharField(max_length=80, blank=True, db_index=True, help_text="Delivery route, e.g. Route A / Morning.")
    area = models.CharField(max_length=120, blank=True)
    address = models.TextField(blank=True)

    # WhatsApp & billing (Part 2)
    whatsapp_group_name = models.CharField(max_length=120, blank=True)
    whatsapp_group_link = models.URLField(blank=True, help_text="Invite link, e.g. https://chat.whatsapp.com/…")
    whatsapp_group_id = models.CharField(
        max_length=120, blank=True, help_text="Group ID used by your WhatsApp gateway (for automated sending)."
    )
    send_bill_to_group = models.BooleanField(default=True, help_text="Send the nightly bill to the WhatsApp group.")
    send_bill_to_phones = models.BooleanField(default=True, help_text="Send the nightly bill to billing contacts.")
    auto_billing = models.BooleanField(default=True, help_text="Include this shop in the automatic 1:00 AM billing.")

    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    objects = ShopQuerySet.as_manager()

    class Meta:
        ordering = ["route", "name"]
        constraints = [models.UniqueConstraint(fields=["name", "area"], name="unique_shop_name_area")]

    def __str__(self):
        return f"{self.name} ({self.area})" if self.area else self.name

    @property
    def billing_phones(self):
        return [c.phone for c in self.contacts.all() if c.receives_bill]

    @property
    def primary_phone(self):
        contact = next(iter(self.contacts.all()), None)
        return contact.phone if contact else ""


class ShopContact(models.Model):
    """One shop can have many phone numbers (owner, manager, accounts…)."""

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=80, blank=True)
    phone = models.CharField(max_length=20, validators=[phone_validator])
    is_whatsapp = models.BooleanField(default=True)
    receives_bill = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["shop", "phone"], name="unique_shop_phone")]

    def __str__(self):
        return f"{self.name or 'Contact'} – {self.phone}"
