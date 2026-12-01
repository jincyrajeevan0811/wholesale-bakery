from django import forms
from django.contrib.auth import get_user_model

from core.forms import DateInput, StyledForm, StyledModelForm

from .models import (
    ExpenseEntry, IncomeEntry, RawMaterial, RawMaterialStockEntry, SalaryAdvance, SalaryRecord,
    StaffSalaryProfile, Vehicle,
)
from .services import CYCLE_CHOICES

User = get_user_model()


class StaffProfileForm(StyledModelForm):
    class Meta:
        model = StaffSalaryProfile
        fields = ("full_name", "user", "designation", "phone", "pay_cycle", "monthly_salary", "daily_rate",
                  "pay_31st_day", "auto_deduct_advances", "joined_on", "payment_details", "notes", "is_active")
        widgets = {"joined_on": DateInput(), "notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        taken = StaffSalaryProfile.objects.exclude(pk=self.instance.pk).exclude(user=None).values_list("user_id", flat=True)
        self.fields["user"].queryset = User.objects.filter(is_active=True).exclude(pk__in=taken)
        self.fields["user"].required = False
        self.fields["user"].label = "Linked login (optional)"


class AdvanceForm(StyledModelForm):
    class Meta:
        model = SalaryAdvance
        fields = ("staff", "date", "amount", "payment_mode", "note")
        widgets = {"date": DateInput(), "note": forms.TextInput(attrs={"placeholder": "Reason, e.g. medical, festival"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["staff"].queryset = StaffSalaryProfile.objects.filter(is_active=True)


class PeriodPickerForm(StyledForm):
    month = forms.CharField(widget=forms.TextInput(attrs={"type": "month"}))
    cycle = forms.ChoiceField(choices=CYCLE_CHOICES)


class SalaryRecordForm(StyledModelForm):
    class Meta:
        model = SalaryRecord
        fields = ("unpaid_leave_days", "bonus", "other_deductions", "advance_deduction",
                  "status", "paid_on", "payment_mode", "notes")
        widgets = {"paid_on": DateInput()}


class RawMaterialForm(StyledModelForm):
    class Meta:
        model = RawMaterial
        fields = ("name", "unit", "notes", "is_active")


class StockEntryForm(StyledModelForm):
    class Meta:
        model = RawMaterialStockEntry
        fields = ("date", "material", "quantity", "unit", "unit_cost", "total_cost", "supplier",
                  "invoice_no", "payment_mode", "notes")
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["material"].queryset = RawMaterial.objects.filter(is_active=True)
        self.fields["unit"].help_text = "Defaults to the material's unit."

    def clean(self):
        data = super().clean()
        if data.get("unit_cost") is None and data.get("total_cost") is None:
            raise forms.ValidationError("Enter the unit cost or the total cost so it counts in expenses.")
        return data


class VehicleForm(StyledModelForm):
    class Meta:
        model = Vehicle
        fields = ("name", "registration_no", "fuel_type", "is_active")


class ExpenseForm(StyledModelForm):
    class Meta:
        model = ExpenseEntry
        fields = ("date", "category", "amount", "vehicle", "reference", "odometer_km", "description",
                  "paid_to", "payment_mode")
        widgets = {"date": DateInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vehicle"].queryset = Vehicle.objects.filter(is_active=True)


class IncomeForm(StyledModelForm):
    class Meta:
        model = IncomeEntry
        fields = ("date", "source", "amount", "description")
        widgets = {"date": DateInput()}
