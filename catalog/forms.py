from django import forms

from core.forms import StyledModelForm

from .models import Product, Shop, ShopContact


class ProductForm(StyledModelForm):
    class Meta:
        model = Product
        fields = (
            "name", "code", "description", "pieces_per_packet", "price_per_packet",
            "price_per_piece", "display_order", "is_default", "is_active",
        )


class ShopForm(StyledModelForm):
    class Meta:
        model = Shop
        fields = (
            "name", "owner_name", "route", "area", "address",
            "whatsapp_group_name", "whatsapp_group_link", "whatsapp_group_id",
            "send_bill_to_group", "send_bill_to_phones", "auto_billing", "notes", "is_active",
        )
        widgets = {"address": forms.Textarea(attrs={"rows": 2}), "notes": forms.Textarea(attrs={"rows": 2})}


class ShopContactForm(StyledModelForm):
    class Meta:
        model = ShopContact
        fields = ("name", "phone", "is_whatsapp", "receives_bill")
        widgets = {"phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "+91 98765 43210"})}


ShopContactFormSet = forms.inlineformset_factory(
    Shop, ShopContact, form=ShopContactForm, extra=1, can_delete=True, min_num=0, validate_min=False
)
