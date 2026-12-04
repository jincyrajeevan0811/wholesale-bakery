import datetime as dt
import json

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import redirect, render

from accounts.decorators import admin_required
from catalog.models import Product, Shop
from core.utils import daterange, money, month_bounds, today
from delivery.models import DeliveryLog
from production.models import ProductionLog
from production.services import master_board
from stock.models import DailyReconciliation


@login_required
def home(request):
    """Send each role to its own screen."""
    user = request.user
    if user.is_admin_role:
        return redirect("core:dashboard")
    if user.is_master_role:
        return redirect("production:master_home")
    if user.is_delivery_role:
        return redirect("delivery:home")
    return render(request, "403.html", status=403)


@admin_required
def dashboard(request):
    day = today()
    production = ProductionLog.objects.filter(production_date=day).aggregate(
        produced=Sum("quantity_pieces", filter=~Q(status=ProductionLog.Status.REJECTED)),
        verified=Sum("quantity_pieces", filter=Q(status=ProductionLog.Status.VERIFIED)),
        pending=Count("id", filter=Q(status=ProductionLog.Status.PENDING)),
    )
    deliveries = DeliveryLog.objects.valid().on(day)
    delivery_totals = deliveries.totals()
    shops_served = deliveries.order_by().values("shop").distinct().count()
    active_shops = Shop.objects.active().count()

    board = master_board(day)
    total_target = sum(r.total_target for r in board)

    # 14-day trend
    start = day - dt.timedelta(days=13)
    produced = dict(
        ProductionLog.objects.counted().filter(production_date__range=(start, day))
        .values_list("production_date").annotate(t=Sum("quantity_pieces"))
    )
    delivered = dict(
        DeliveryLog.objects.valid().filter(delivery_date__range=(start, day))
        .values_list("delivery_date").annotate(t=Sum("total_pieces"))
    )
    sales = dict(
        DeliveryLog.objects.valid().filter(delivery_date__range=(start, day))
        .values_list("delivery_date").annotate(t=Sum("amount"))
    )
    trend = {"labels": [], "produced": [], "delivered": [], "sales": []}
    for d in daterange(start, day):
        trend["labels"].append(d.strftime("%d %b"))
        trend["produced"].append(produced.get(d) or 0)
        trend["delivered"].append(delivered.get(d) or 0)
        trend["sales"].append(float(sales.get(d) or 0))

    # Month to date snapshot
    from finance.services import financial_summary

    month_start, _ = month_bounds(day.year, day.month)
    mtd = financial_summary(month_start, day)

    recent = DeliveryLog.objects.valid().select_related("shop", "product", "delivery_boy").order_by("-created_at")[:8]
    recon_done = DailyReconciliation.objects.filter(date=day).count()
    recent_shortages = DailyReconciliation.objects.filter(shortage_pieces__gt=0).select_related("product")[:5]

    return render(request, "core/dashboard.html", {
        "day": day, "production": production, "delivery_totals": delivery_totals,
        "shops_served": shops_served, "active_shops": active_shops,
        "board": board, "total_target": total_target,
        "trend_json": json.dumps(trend), "mtd": mtd, "recent": recent,
        "recon_done": recon_done, "product_count": Product.objects.active().count(),
        "recent_shortages": recent_shortages, "sales_today": money(delivery_totals["amount"]),
    })


@admin_required
def stored_file(request, name):
    """Admin-only access to a file kept by DatabaseStorage (used by Django admin 'Currently:' links)."""
    import mimetypes

    from django.http import Http404, HttpResponse

    from core.models import StoredFile

    obj = StoredFile.objects.filter(name=name).first()
    if obj is None:
        raise Http404
    content_type = obj.content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
    response = HttpResponse(bytes(obj.content), content_type=content_type)
    response["Cache-Control"] = "private, max-age=3600"
    return response
