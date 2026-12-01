import datetime as dt

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, master_required
from catalog.models import Product
from core.utils import get_date_param, parse_date, today

from .forms import AdminProductionForm, MasterProductionForm, MasterTargetForm, ReviewForm, masters_queryset
from .models import MasterTarget, ProductionLog
from .services import master_board, master_progress


# ============================================================ Master screen
@master_required
def master_home(request):
    """The only screen a Master sees: target, progress, entry form, today's entries."""
    day = today()
    form = MasterProductionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        log = form.save(commit=False)
        log.master = request.user
        log.created_by = request.user
        log.production_date = day
        log.save()
        messages.success(request, f"Logged {log.quantity_pieces} pcs of {log.product}. Awaiting verification.")
        return redirect("production:master_home")

    progress = master_progress(request.user, day)
    entries = ProductionLog.objects.filter(master=request.user, production_date=day).select_related("product")
    week_start = day - dt.timedelta(days=6)
    week = (
        ProductionLog.objects.counted().filter(master=request.user, production_date__gte=week_start)
        .values("production_date").annotate(total=Sum("quantity_pieces")).order_by("-production_date")
    )
    return render(request, "production/master_home.html", {
        "form": form, "progress": progress, "entries": entries, "week": week, "day": day,
    })


@master_required
def master_log_edit(request, pk):
    log = get_object_or_404(ProductionLog, pk=pk, master=request.user)
    if not log.is_editable_by_master:
        messages.error(request, "Only today's pending entries can be edited.")
        return redirect("production:master_home")
    form = MasterProductionForm(request.POST or None, request.FILES or None, instance=log)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Entry updated.")
        return redirect("production:master_home")
    return render(request, "partials/form_page.html", {
        "form": form, "title": "Edit production entry", "back_url": "production:master_home",
        "submit_label": "Save entry", "multipart": True, "narrow": True,
    })


@master_required
def master_history(request):
    logs = ProductionLog.objects.filter(master=request.user).select_related("product")
    page = Paginator(logs, 30).get_page(request.GET.get("page"))
    return render(request, "production/master_history.html", {"page_obj": page})


# ============================================================ Admin board
@admin_required
def log_list(request):
    day = get_date_param(request)
    start = parse_date(request.GET.get("start"))
    end = parse_date(request.GET.get("end"))
    logs = ProductionLog.objects.select_related("master", "product", "verified_by")
    if start and end:
        logs = logs.filter(production_date__range=(min(start, end), max(start, end)))
    else:
        logs = logs.filter(production_date=day)
    master_id = request.GET.get("master", "")
    status = request.GET.get("status", "")
    if master_id:
        logs = logs.filter(master_id=master_id)
    if status:
        logs = logs.filter(status=status)

    totals = logs.aggregate(
        all=Sum("quantity_pieces"),
        verified=Sum("quantity_pieces", filter=Q(status=ProductionLog.Status.VERIFIED)),
        pending=Sum("quantity_pieces", filter=Q(status=ProductionLog.Status.PENDING)),
        rejected=Sum("quantity_pieces", filter=Q(status=ProductionLog.Status.REJECTED)),
        pending_count=Count("id", filter=Q(status=ProductionLog.Status.PENDING)),
    )
    return render(request, "production/log_list.html", {
        "day": day, "start": start, "end": end, "logs": logs, "totals": totals,
        "board": master_board(day) if not (start and end) else None,
        "masters": masters_queryset(), "master_id": master_id, "status": status,
        "statuses": ProductionLog.Status.choices,
        "prev_day": day - dt.timedelta(days=1), "next_day": day + dt.timedelta(days=1),
    })


@admin_required
def log_detail(request, pk):
    log = get_object_or_404(ProductionLog.objects.select_related("master", "product", "verified_by", "target"), pk=pk)
    return render(request, "production/log_detail.html", {"log": log, "review_form": ReviewForm(initial={"status": log.status})})


@admin_required
@require_POST
def log_review(request, pk):
    log = get_object_or_404(ProductionLog, pk=pk)
    form = ReviewForm(request.POST)
    if form.is_valid():
        log.set_status(form.cleaned_data["status"], request.user, form.cleaned_data["review_note"])
        messages.success(request, f"Entry #{log.pk} marked {log.get_status_display()}.")
    else:
        messages.error(request, "Invalid review.")
    nxt = request.POST.get("next")
    if nxt == "detail":
        return redirect("production:log_detail", pk=log.pk)
    return redirect(f"{_url('production:log_list')}?date={log.production_date.isoformat()}")


@admin_required
@require_POST
def log_bulk_verify(request):
    day = parse_date(request.POST.get("date"), today())
    ids = request.POST.getlist("ids")
    logs = ProductionLog.objects.filter(pk__in=ids, status=ProductionLog.Status.PENDING)
    count = 0
    for log in logs:
        log.set_status(ProductionLog.Status.VERIFIED, request.user, "Bulk verified")
        count += 1
    messages.success(request, f"Verified {count} entr{'y' if count == 1 else 'ies'}.")
    return redirect(f"{_url('production:log_list')}?date={day.isoformat()}")


@admin_required
def log_create(request):
    initial = {"production_date": get_date_param(request), "product": getattr(Product.get_default(), "pk", None)}
    form = AdminProductionForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        log = form.save(commit=False)
        log.created_by = request.user
        if log.status != ProductionLog.Status.PENDING:
            from django.utils import timezone

            log.verified_by, log.verified_at = request.user, timezone.now()
        log.save()
        messages.success(request, "Production entry added.")
        return redirect(f"{_url('production:log_list')}?date={log.production_date.isoformat()}")
    return render(request, "partials/form_page.html", {
        "form": form, "title": "Add production entry", "subtitle": "Back-dated or corrective entry on behalf of a master.",
        "back_url": "production:log_list", "submit_label": "Save entry", "multipart": True,
    })


@admin_required
def log_edit(request, pk):
    log = get_object_or_404(ProductionLog, pk=pk)
    form = AdminProductionForm(request.POST or None, request.FILES or None, instance=log)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Production entry updated.")
        return redirect("production:log_detail", pk=log.pk)
    return render(request, "partials/form_page.html", {
        "form": form, "title": f"Edit production entry #{log.pk}", "back_href": _url("production:log_detail", pk=log.pk),
        "submit_label": "Save changes", "multipart": True,
    })


# ============================================================ Targets
@admin_required
def target_list(request):
    show = request.GET.get("show", "current")
    targets = MasterTarget.objects.select_related("master", "product")
    if show == "current":
        targets = MasterTarget.active_on(today()).select_related("master", "product")
    return render(request, "production/target_list.html", {"targets": targets, "show": show})


@admin_required
def target_create(request):
    form = MasterTargetForm(request.POST or None, initial={"target_pieces": 1500, "product": getattr(Product.get_default(), "pk", None)})
    if request.method == "POST" and form.is_valid():
        target = form.save(commit=False)
        target.created_by = request.user
        target.save()
        messages.success(request, f"Target set: {target}.")
        return redirect("production:target_list")
    return render(request, "partials/form_page.html", {
        "form": form, "title": "Set daily target",
        "subtitle": "To change a target, end the current one and add a new one – history stays intact for incentive calculations.",
        "back_url": "production:target_list", "submit_label": "Save target",
    })


@admin_required
def target_edit(request, pk):
    target = get_object_or_404(MasterTarget, pk=pk)
    form = MasterTargetForm(request.POST or None, instance=target)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Target updated.")
        return redirect("production:target_list")
    return render(request, "partials/form_page.html", {
        "form": form, "title": f"Edit target · {target.master}", "back_url": "production:target_list",
        "submit_label": "Save target",
    })


# ============================================================ Proof file
def proof_file(request, pk):
    """Stream a proof photo to its owner or an admin only (never public)."""
    if not request.user.is_authenticated:
        raise PermissionDenied
    log = get_object_or_404(ProductionLog, pk=pk)
    if not (request.user.is_admin_role or log.master_id == request.user.pk):
        raise PermissionDenied
    if not log.proof_image:
        raise Http404
    try:
        return FileResponse(log.proof_image.open("rb"))
    except FileNotFoundError as exc:
        raise Http404 from exc


def _url(name, **kwargs):
    from django.urls import reverse

    return reverse(name, kwargs=kwargs or None)
