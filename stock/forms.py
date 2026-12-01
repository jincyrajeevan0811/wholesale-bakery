from django import forms

from core.forms import StyledModelForm

from .models import DailyReconciliation


class ReconciliationForm(StyledModelForm):
    class Meta:
        model = DailyReconciliation
        fields = ("closing_packets", "closing_loose_pieces", "damaged_pieces", "opening_pieces", "notes")
        widgets = {
            "closing_packets": forms.NumberInput(attrs={"min": 0, "inputmode": "numeric", "data-calc": "packets"}),
            "closing_loose_pieces": forms.NumberInput(attrs={"min": 0, "inputmode": "numeric", "data-calc": "loose"}),
            "damaged_pieces": forms.NumberInput(attrs={"min": 0, "inputmode": "numeric", "data-calc": "damaged"}),
            "opening_pieces": forms.NumberInput(attrs={"min": 0, "inputmode": "numeric", "data-calc": "opening"}),
            "notes": forms.Textarea(attrs={"rows": 2, "placeholder": "Remarks about the closing count"}),
        }
        labels = {
            "closing_packets": "Remaining packets",
            "closing_loose_pieces": "Remaining loose pieces",
            "opening_pieces": "Opening stock (pieces)",
        }
