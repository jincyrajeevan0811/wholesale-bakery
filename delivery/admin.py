from django.contrib import admin

from .models import DeliveryChange, DeliveryLog


class DeliveryChangeInline(admin.TabularInline):
    model = DeliveryChange
    extra = 0
    readonly_fields = ("action", "changed_by", "changed_at", "before", "after", "reason")
    can_delete = False


@admin.register(DeliveryLog)
class DeliveryLogAdmin(admin.ModelAdmin):
    list_display = ("delivery_date", "shop", "product", "packets", "loose_pieces", "total_pieces",
                    "amount", "delivery_boy", "created_at", "updated_at", "is_void")
    list_filter = ("delivery_date", "product", "is_void", "shop__route")
    search_fields = ("shop__name",)
    date_hierarchy = "delivery_date"
    readonly_fields = ("total_pieces", "pieces_per_packet", "rate_per_packet", "rate_per_piece", "amount",
                       "created_at", "updated_at")
    inlines = [DeliveryChangeInline]
