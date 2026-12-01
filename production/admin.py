from django.contrib import admin

from .models import MasterTarget, ProductionLog


@admin.register(MasterTarget)
class MasterTargetAdmin(admin.ModelAdmin):
    list_display = ("master", "product", "target_pieces", "effective_from", "effective_to")
    list_filter = ("product", "master")


@admin.register(ProductionLog)
class ProductionLogAdmin(admin.ModelAdmin):
    list_display = ("production_date", "master", "product", "shift", "quantity_pieces", "status", "created_at")
    list_filter = ("status", "production_date", "product", "master")
    date_hierarchy = "production_date"
    readonly_fields = ("created_at", "updated_at", "verified_at", "target_pieces_snapshot")
