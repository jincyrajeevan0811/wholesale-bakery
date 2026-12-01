from django.contrib import admin

from .models import BillDispatch, ShopBill, ShopBillLine


class ShopBillLineInline(admin.TabularInline):
    model = ShopBillLine
    extra = 0


class BillDispatchInline(admin.TabularInline):
    model = BillDispatch
    extra = 0
    readonly_fields = ("channel", "recipient", "backend", "status", "detail", "attempted_at")


@admin.register(ShopBill)
class ShopBillAdmin(admin.ModelAdmin):
    list_display = ("bill_no", "bill_date", "shop", "delivery_count", "total_pieces", "total_amount", "status")
    list_filter = ("status", "bill_date")
    search_fields = ("bill_no", "shop__name")
    inlines = [ShopBillLineInline, BillDispatchInline]
