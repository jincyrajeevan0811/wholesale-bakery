from django.contrib import admin

from .models import DailyReconciliation


@admin.register(DailyReconciliation)
class DailyReconciliationAdmin(admin.ModelAdmin):
    list_display = ("date", "product", "opening_pieces", "produced_pieces", "delivered_pieces",
                    "closing_pieces", "shortage_pieces", "shortage_value", "reconciled_by")
    list_filter = ("product", "date")
    date_hierarchy = "date"
    readonly_fields = ("closing_pieces", "expected_closing_pieces", "shortage_pieces", "shortage_value")
