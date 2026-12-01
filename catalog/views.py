from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required

from .forms import ProductForm, ShopContactFormSet, ShopForm
from .models import Product, Shop


# ---------------------------------------------------------------- products
@admin_required
def product_list(request):
    products = Product.objects.all()
    return render(request, "catalog/product_list.html", {"products": products})


@admin_required
def product_create(request):
    form = ProductForm(request.POST or None, initial={"pieces_per_packet": 25})
    if request.method == "POST" and form.is_valid():
        product = form.save()
        messages.success(request, f"Product “{product}” added.")
        return redirect("catalog:product_list")
    return render(request, "partials/form_page.html", {
        "form": form, "title": "Add product",
        "subtitle": "Configure packet size and pricing. Everything else is calculated from these.",
        "back_url": "catalog:product_list", "submit_label": "Save product",
    })


@admin_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Product “{product}” updated.")
        return redirect("catalog:product_list")
    return render(request, "partials/form_page.html", {
        "form": form, "title": f"Edit product · {product}",
        "subtitle": "Changing rates does not alter past deliveries; each delivery keeps its own rate snapshot.",
        "back_url": "catalog:product_list", "submit_label": "Save changes",
    })


@admin_required
@require_POST
def product_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = not product.is_active
    product.save(update_fields=["is_active", "updated_at"])
    messages.info(request, f"“{product}” is now {'active' if product.is_active else 'inactive'}.")
    return redirect("catalog:product_list")


# ------------------------------------------------------------------- shops
@admin_required
def shop_list(request):
    shops = Shop.objects.prefetch_related("contacts").annotate(contact_count=Count("contacts"))
    q = request.GET.get("q", "").strip()
    route = request.GET.get("route", "")
    status = request.GET.get("status", "active")
    if q:
        shops = shops.filter(
            Q(name__icontains=q) | Q(area__icontains=q) | Q(owner_name__icontains=q) | Q(contacts__phone__icontains=q)
        ).distinct()
    if route:
        shops = shops.filter(route=route)
    if status == "active":
        shops = shops.filter(is_active=True)
    elif status == "inactive":
        shops = shops.filter(is_active=False)
    routes = Shop.objects.exclude(route="").values_list("route", flat=True).distinct().order_by("route")
    return render(request, "catalog/shop_list.html", {
        "shops": shops, "q": q, "route": route, "status": status, "routes": routes,
    })


def _shop_form_view(request, shop=None):
    form = ShopForm(request.POST or None, instance=shop)
    formset = ShopContactFormSet(request.POST or None, instance=shop or Shop(), prefix="contacts")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            saved = form.save()
            formset.instance = saved
            formset.save()
        messages.success(request, f"Shop “{saved}” saved.")
        return redirect("catalog:shop_detail", pk=saved.pk)
    billing_names = ("whatsapp_group_name", "whatsapp_group_link", "whatsapp_group_id",
                     "send_bill_to_group", "send_bill_to_phones", "auto_billing")
    return render(request, "catalog/shop_form.html", {
        "form": form, "formset": formset, "shop": shop,
        "detail_fields": [f for f in form.visible_fields() if f.name not in billing_names],
        "billing_fields": [form[name] for name in billing_names],
    })


@admin_required
def shop_create(request):
    return _shop_form_view(request)


@admin_required
def shop_edit(request, pk):
    return _shop_form_view(request, get_object_or_404(Shop, pk=pk))


@admin_required
@require_POST
def shop_toggle(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    shop.is_active = not shop.is_active
    shop.save(update_fields=["is_active", "updated_at"])
    messages.info(request, f"“{shop}” is now {'active' if shop.is_active else 'inactive'}.")
    nxt = request.POST.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect("catalog:shop_list")


@admin_required
def shop_detail(request, pk):
    from billing.models import ShopBill
    from delivery.models import DeliveryLog

    shop = get_object_or_404(Shop.objects.prefetch_related("contacts"), pk=pk)
    daily = (
        DeliveryLog.objects.valid().filter(shop=shop)
        .values("delivery_date")
        .annotate(drops=Count("id"), packets=Sum("packets"), loose=Sum("loose_pieces"),
                  pieces=Sum("total_pieces"), amount=Sum("amount"))
        .order_by("-delivery_date")[:30]
    )
    bills = ShopBill.objects.filter(shop=shop).order_by("-bill_date")[:10]
    return render(request, "catalog/shop_detail.html", {"shop": shop, "daily": daily, "bills": bills})
