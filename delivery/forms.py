from django import forms
from django.contrib.auth import get_user_model

from catalog.models import Product, Shop
from core.forms import DateInput, StyledForm, StyledModelForm

from .models import DeliveryLog

User = get_user_model()


class ProductSelect(forms.Select):
    """Adds data-ppp (pieces per packet) and rates to each option for the live total preview."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        instance = getattr(value, "instance", None)
        if instance is not None:
            option["attrs"]["data-ppp"] = instance.pieces_per_packet
            option["attrs"]["data-packet-rate"] = str(instance.effective_packet_price)
            option["attrs"]["data-piece-rate"] = str(instance.effective_piece_price)
        return option


class DeliveryForm(StyledModelForm):
    class Meta:
        model = DeliveryLog
        fields = ("shop", "product", "packets", "loose_pieces", "note")
        widgets = {
            "product": ProductSelect(),
            "packets": forms.NumberInput(attrs={"min": 0, "inputmode": "numeric", "data-calc": "packets"}),
            "loose_pieces": forms.NumberInput(attrs={"min": 0, "inputmode": "numeric", "data-calc": "loose"}),
            "note": forms.TextInput(attrs={"placeholder": "Optional note"}),
        }
        labels = {"loose_pieces": "Loose pieces"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["shop"].queryset = Shop.objects.active()
        self.fields["shop"].empty_label = "— Select shop —"
        self.fields["product"].queryset = Product.objects.active()
        self.fields["product"].empty_label = None
        self.fields["packets"].widget.attrs["data-calc"] = "packets"
        self.fields["loose_pieces"].widget.attrs["data-calc"] = "loose"
        self.fields["product"].widget.attrs["data-calc"] = "product"
        self.fields["packets"].required = False
        self.fields["loose_pieces"].required = False
        if not self.instance.pk:
            default = Product.get_default()
            if default:
                self.fields["product"].initial = default.pk
            self.fields["packets"].initial = None
            self.fields["loose_pieces"].initial = None

    def clean_packets(self):
        return self.cleaned_data.get("packets") or 0

    def clean_loose_pieces(self):
        return self.cleaned_data.get("loose_pieces") or 0


class AdminDeliveryForm(DeliveryForm):
    class Meta(DeliveryForm.Meta):
        fields = ("delivery_date", "delivery_boy", "shop", "product", "packets", "loose_pieces", "note")
        widgets = {**DeliveryForm.Meta.widgets, "delivery_date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["delivery_boy"].queryset = User.objects.filter(is_active=True).exclude(role=User.Role.MASTER)


class VoidForm(StyledForm):
    reason = forms.CharField(max_length=200, widget=forms.TextInput(attrs={"placeholder": "Reason for voiding"}))
