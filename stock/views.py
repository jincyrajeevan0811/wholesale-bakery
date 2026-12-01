import datetime as dt

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.decorators import admin_required
from catalog.models import Product
from core.utils import get_date_param, get_period_params

from .forms import ReconciliationForm
from .models import DailyReconciliation


@admin_required
def reconcile(request):
    """Nightly closing screen: one product at a time, with live calculation preview."""
    day = get_date_param(request)
    products = list(Product.objects.active())
    if not products:
        messages.warning(request, "Add a product first.")
        return redirect("catalog:product_create")
    product = next((p for p in products if str(p.pk) == request.GET.get("product")), products[0])

    record = DailyReconciliation.objects.filter(date=day, product=product).first()
    is_new = record is None
    if is_new:
        record = DailyReconciliation(
            date=day, product=product, pieces_per_packet=product.pieces_per_packet,
            opening_pieces=DailyReconciliation.previous_closing(product, day),
        )
    record.pull_live_totals()
    record.calculate()

    form = ReconciliationForm(request.POST or None, instance=record)
    if request.method == "POST" and form.is_valid():
        rec = form.save(commit=False)
        rec.reconciled_by = request.user
        rec.pull_live_totals()
        rec.save()
        level = messages.warning if rec.shortage_pieces > 0 else messages.success
        level(request, f"{product} closed for {day:%d %b %Y}: {rec.status_label} of {rec.shortage_abs} pcs.")
        return redirect(f"{reverse('stock:reconcile')}?date={day.isoformat()}&product={product.pk}")

    done = set(DailyReconciliation.objects.filter(date=day).values_list("product_id", flat=True))
    return render(request, "stock/reconcile.html", {
        "day": day, "product": product, "products": products, "record": record, "form": form,
        "is_new": is_new, "done": done,
        "prev_day": day - dt.timedelta(days=1), "next_day": day + dt.timedelta(days=1),
    })


@admin_required
def reconciliation_list(request):
    start, end, month = get_period_params(request)
    records = DailyReconciliation.objects.filter(date__range=(start, end)).select_related("product", "reconciled_by")
    product_id = request.GET.get("product", "")
    if product_id:
        records = records.filter(product_id=product_id)
    totals = records.aggregate(
        produced=Sum("produced_pieces"), delivered=Sum("delivered_pieces"),
        shortage=Sum("shortage_pieces"), shortage_value=Sum("shortage_value"), damaged=Sum("damaged_pieces"),
    )
    return render(request, "stock/list.html", {
        "records": records, "totals": totals, "month": month, "start": start, "end": end,
        "products": Product.objects.all(), "product_id": product_id,
    })
