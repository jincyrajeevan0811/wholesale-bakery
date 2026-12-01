import datetime as dt

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.http import Http404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, delivery_required
from catalog.models import Shop
from core.utils import get_date_param, parse_date, today

from .forms import AdminDeliveryForm, DeliveryForm, VoidForm
from .models import DeliveryChange, DeliveryLog


def _record(log, action, user, before=None, reason=""):
    DeliveryChange.objects.create(
        log=log, action=action, changed_by=user, before=before or {}, after=log.snapshot(), reason=reason
    )


# ============================================================ Delivery boy screen
@delivery_required
def delivery_home(request):
    day = today()
    form = DeliveryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            log = form.save(commit=False)
            log.delivery_boy = request.user
            log.updated_by = request.user
            log.delivery_date = day
            log.save()
            _record(log, DeliveryChange.Action.CREATED, request.user)
        messages.success(
            request,
            f"Saved: {log.display_quantity} {log.product} → {log.shop} = {log.total_pieces} pcs "
            f"at {timezone.localtime(log.created_at):%I:%M %p}.",
        )
        # Keep the shop/product selected for fast consecutive entries.
        return redirect(f"{reverse('delivery:home')}?last_shop={log.shop_id}")

    if request.method == "GET" and request.GET.get("last_shop"):
        form.fields["shop"].initial = request.GET.get("last_shop")

    mine = DeliveryLog.objects.on(day).filter(delivery_boy=request.user).select_related("shop", "product")
    totals = mine.valid().totals()
    per_shop = mine.valid().per_shop()
    return render(request, "delivery/home.html", {
        "form": form, "entries": mine, "totals": totals, "per_shop": per_shop, "day": day,
    })


@delivery_required
def delivery_edit(request, pk):
    log = get_object_or_404(DeliveryLog.objects.select_related("shop", "product"), pk=pk)
    is_admin = request.user.is_admin_role
    if not is_admin and (log.delivery_boy_id != request.user.pk or not log.is_editable_today):
        raise PermissionDenied("You can only edit your own deliveries from today.")
    form_class = AdminDeliveryForm if is_admin else DeliveryForm
    before = log.snapshot()
    form = form_class(request.POST or None, instance=log)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            log = form.save(commit=False)
            log.updated_by = request.user
            log.save()
            _record(log, DeliveryChange.Action.UPDATED, request.user, before=before)
        messages.success(request, "Delivery updated. The change is recorded with a timestamp.")
        if is_admin:
            return redirect("delivery:shop_day", shop_pk=log.shop_id, date=log.delivery_date.isoformat())
        return redirect("delivery:home")
    return render(request, "delivery/edit.html", {"form": form, "log": log})


@delivery_required
def delivery_history(request):
    logs = DeliveryLog.objects.filter(delivery_boy=request.user).select_related("shop", "product")
    page = Paginator(logs, 40).get_page(request.GET.get("page"))
    return render(request, "delivery/history.html", {"page_obj": page})


# ============================================================ Admin: summary & drill-down
@admin_required
def delivery_summary(request):
    day = get_date_param(request)
    logs = DeliveryLog.objects.valid().on(day)
    route = request.GET.get("route", "")
    if route:
        logs = logs.filter(shop__route=route)
    per_shop = list(logs.per_shop())
    per_product = logs.per_product()
    totals = logs.totals()
    voided = DeliveryLog.objects.on(day).filter(is_void=True).count()
    routes = Shop.objects.exclude(route="").values_list("route", flat=True).distinct().order_by("route")
    return render(request, "delivery/summary.html", {
        "day": day, "per_shop": per_shop, "per_product": per_product, "totals": totals,
        "voided": voided, "routes": routes, "route": route,
        "prev_day": day - dt.timedelta(days=1), "next_day": day + dt.timedelta(days=1),
    })


@admin_required
def shop_day_detail(request, shop_pk, date):
    """Drill-down: each individual drop with exact created / updated times for CCTV checks."""
    shop = get_object_or_404(Shop, pk=shop_pk)
    day = parse_date(date)
    if day is None:
        raise Http404("Invalid date")
    logs = (
        DeliveryLog.objects.on(day).filter(shop=shop)
        .select_related("product", "delivery_boy", "updated_by")
        .prefetch_related("changes__changed_by")
        .order_by("created_at")
    )
    totals = logs.valid().totals()
    per_product = logs.valid().per_product()
    return render(request, "delivery/shop_day.html", {
        "shop": shop, "day": day, "logs": logs, "totals": totals, "per_product": per_product,
        "void_form": VoidForm(),
        "prev_day": day - dt.timedelta(days=1), "next_day": day + dt.timedelta(days=1),
    })


@admin_required
def delivery_create_admin(request):
    initial = {"delivery_date": get_date_param(request), "delivery_boy": request.user.pk}
    if request.GET.get("shop"):
        initial["shop"] = request.GET["shop"]
    form = AdminDeliveryForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            log = form.save(commit=False)
            log.updated_by = request.user
            log.save()
            _record(log, DeliveryChange.Action.CREATED, request.user, reason="Entered by admin")
        messages.success(request, "Delivery recorded.")
        return redirect("delivery:shop_day", shop_pk=log.shop_id, date=log.delivery_date.isoformat())
    return render(request, "delivery/edit.html", {"form": form, "log": None})


@admin_required
@require_POST
def delivery_void(request, pk):
    log = get_object_or_404(DeliveryLog, pk=pk)
    form = VoidForm(request.POST)
    if form.is_valid() and not log.is_void:
        before = log.snapshot()
        log.is_void = True
        log.void_reason = form.cleaned_data["reason"]
        log.updated_by = request.user
        log.save()
        _record(log, DeliveryChange.Action.VOIDED, request.user, before=before, reason=log.void_reason)
        messages.warning(request, f"Delivery #{log.pk} voided. It no longer counts toward stock or bills.")
    else:
        messages.error(request, "Please give a reason to void this delivery.")
    return redirect("delivery:shop_day", shop_pk=log.shop_id, date=log.delivery_date.isoformat())
