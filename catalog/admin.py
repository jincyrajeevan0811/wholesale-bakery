from django.contrib import admin

from .models import Product, Shop, ShopContact


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "pieces_per_packet", "price_per_packet", "price_per_piece", "is_default", "is_active")
    list_editable = ("is_active",)
    prepopulated_fields = {"code": ("name",)}


class ShopContactInline(admin.TabularInline):
    model = ShopContact
    extra = 1


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ("name", "route", "area", "whatsapp_group_name", "auto_billing", "is_active")
    list_filter = ("route", "is_active", "auto_billing")
    search_fields = ("name", "area", "owner_name", "contacts__phone")
    inlines = [ShopContactInline]
