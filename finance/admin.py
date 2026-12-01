from django.contrib import admin

from .models import (
    ExpenseEntry, IncomeEntry, RawMaterial, RawMaterialStockEntry, SalaryAdvance, SalaryRecord, StaffSalaryProfile,
    Vehicle,
)


@admin.register(StaffSalaryProfile)
class StaffSalaryProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "designation", "pay_cycle", "monthly_salary", "daily_rate", "is_active")
    list_filter = ("pay_cycle", "is_active")
    search_fields = ("full_name", "phone")


@admin.register(SalaryAdvance)
class SalaryAdvanceAdmin(admin.ModelAdmin):
    list_display = ("date", "staff", "amount", "note", "payment_mode")
    list_filter = ("date", "staff")


@admin.register(SalaryRecord)
class SalaryRecordAdmin(admin.ModelAdmin):
    list_display = ("staff", "period_start", "period_end", "period_days", "base_amount", "advance_deduction", "net_pay", "status")
    list_filter = ("status", "pay_cycle")


@admin.register(RawMaterial)
class RawMaterialAdmin(admin.ModelAdmin):
    list_display = ("name", "unit", "is_active")


@admin.register(RawMaterialStockEntry)
class RawMaterialStockEntryAdmin(admin.ModelAdmin):
    list_display = ("date", "material", "quantity", "unit", "unit_cost", "total_cost", "supplier")
    list_filter = ("material", "date")


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("name", "registration_no", "fuel_type", "is_active")


@admin.register(ExpenseEntry)
class ExpenseEntryAdmin(admin.ModelAdmin):
    list_display = ("date", "category", "amount", "vehicle", "reference", "description")
    list_filter = ("category", "vehicle", "date")


@admin.register(IncomeEntry)
class IncomeEntryAdmin(admin.ModelAdmin):
    list_display = ("date", "source", "amount", "description")
