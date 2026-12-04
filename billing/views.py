import datetime as dt

import hmac
import os

from django.contrib import messages
from django.http import HttpResponseForbidden, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.decorators import admin_required
from core.utils import get_date_param, parse_date, today

from .dispatch import get_backend
from .models import ShopBill
from .services import dispatch_bill, generate_bill, run_daily_billing, whatsapp_share_links


@admin_required
def bill_list(request):
    day = get_date_param(request, default=today() - dt.timedelta(days=1))
    bills = ShopBill.objects.filter(bill_date=day).select_related("shop").annotate(dispatch_count=Count("dispatches"))
    totals = bills.aggregate(amount=Sum("total_amount"), pieces=Sum("total_pieces"))
    return render(request, "billing/list.html", {
        "day": day, "bills": bills, "totals": totals, "backend": get_backend().name,
        "prev_day": day - dt.timedelta(days=1), "next_day": day + dt.timedelta(days=1),
    })


@admin_required
def bill_detail(request, pk):
    bill = get_object_or_404(ShopBill.objects.select_related("shop").prefetch_related("lines__product", "shop__contacts"), pk=pk)
    from delivery.models import DeliveryLog

    logs = DeliveryLog.objects.valid().on(bill.bill_date).filter(shop=bill.shop).select_related("product").order_by("created_at")
    return render(request, "billing/detail.html", {
        "bill": bill, "logs": logs, "dispatches": bill.dispatches.all(), "share_links": whatsapp_share_links(bill),
    })


@admin_required
@require_POST
def bills_generate(request):
    day = parse_date(request.POST.get("date"), today() - dt.timedelta(days=1))
    send = request.POST.get("send") == "1"
    summary = run_daily_billing(day, send=send, resend=request.POST.get("resend") == "1")
    messages.success(
        request,
        f"{summary['generated']} bill(s) generated for {day:%d %b}"
        + (f"; {summary['sent']} dispatched, {summary['failed']} failed, {summary['skipped']} skipped." if send else "."),
    )
    return redirect(f"{reverse('billing:list')}?date={day.isoformat()}")


@admin_required
@require_POST
def bill_resend(request, pk):
    bill = get_object_or_404(ShopBill, pk=pk)
    bill = generate_bill(bill.shop, bill.bill_date) or bill
    dispatch_bill(bill)
    messages.info(request, f"Bill {bill.bill_no}: {bill.get_status_display()}.")
    return redirect("billing:detail", pk=bill.pk)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def cron_daily_bills(request):
    """
    Called by Vercel Cron (see vercel.json) around 1:00 AM IST.
    Vercel sends `Authorization: Bearer <CRON_SECRET>`; any other caller is refused.
    """
    secret = os.environ.get("CRON_SECRET", "")
    supplied = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(supplied, f"Bearer {secret}"):
        return HttpResponseForbidden("Forbidden")
    bill_date = parse_date(request.GET.get("date"), today() - dt.timedelta(days=1))
    summary = run_daily_billing(bill_date, send=True)
    return JsonResponse({
        "date": bill_date.isoformat(), "generated": summary["generated"], "sent": summary["sent"],
        "skipped": summary["skipped"], "failed": summary["failed"],
    })
