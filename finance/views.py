import json
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from core.utils import get_period_params, money, parse_month, shift_month, today

from .forms import (
    AdvanceForm, ExpenseForm, IncomeForm, PeriodPickerForm, RawMaterialForm, SalaryRecordForm, StaffProfileForm,
    StockEntryForm, VehicleForm,
)
from .models import (
    ExpenseEntry, IncomeEntry, RawMaterial, RawMaterialStockEntry, SalaryAdvance, SalaryRecord, StaffSalaryProfile,
    Vehicle,
)
from .services import CYCLE_CHOICES, compute_salary, cycle_for_date, daily_series, describe_period, financial_summary, period_for


def _form_page(request, form, title, back_url, subtitle="", submit_label="Save"):
    return render(request, "partials/form_page.html", {
        "form": form, "title": title, "subtitle": subtitle, "back_url": back_url, "submit_label": submit_label,
    })


def _crud(request, form_class, instance=None, *, title, back_url, success, initial=None, before_save=None, subtitle=""):
    form = form_class(request.POST or None, instance=instance, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if before_save:
            before_save(obj)
        obj.save()
        messages.success(request, success)
        return redirect(back_url)
    return _form_page(request, form, title, back_url, subtitle=subtitle)


def _set_recorded_by(request):
    def apply(obj):
        if hasattr(obj, "recorded_by_id") and not obj.recorded_by_id:
            obj.recorded_by = request.user
    return apply


# =========================================================================== Staff
@admin_required
def staff_list(request):
    staff = StaffSalaryProfile.objects.select_related("user")
    if request.GET.get("status", "active") == "active":
        staff = staff.filter(is_active=True)
    rows = [(s, s.outstanding_advance()) for s in staff]
    return render(request, "finance/staff_list.html", {"rows": rows, "status": request.GET.get("status", "active")})


@admin_required
def staff_create(request):
    return _crud(request, StaffProfileForm, title="Add staff salary profile", back_url="finance:staff_list",
                 success="Staff profile saved.", subtitle="Choose a 10-day or monthly cycle. 31-day months are handled automatically.")


@admin_required
def staff_edit(request, pk):
    staff = get_object_or_404(StaffSalaryProfile, pk=pk)
    return _crud(request, StaffProfileForm, staff, title=f"Edit · {staff}", back_url="finance:staff_list", success="Staff profile updated.")


@admin_required
def staff_detail(request, pk):
    staff = get_object_or_404(StaffSalaryProfile, pk=pk)
    d = today()
    cycle = "M" if staff.pay_cycle == StaffSalaryProfile.PayCycle.MONTHLY else cycle_for_date(d)
    return render(request, "finance/staff_detail.html", {
        "staff": staff, "advances": staff.advances.all()[:50], "records": staff.salary_records.all()[:24],
        "outstanding": staff.outstanding_advance(), "total_advances": staff.total_advances,
        "recovered": staff.total_recovered(), "current_month": d.strftime("%Y-%m"), "current_cycle": cycle,
    })


# =========================================================================== Advances
@admin_required
def advance_list(request):
    start, end, month = get_period_params(request)
    advances = SalaryAdvance.objects.filter(date__range=(start, end)).select_related("staff", "recorded_by")
    staff_id = request.GET.get("staff", "")
    if staff_id:
        advances = advances.filter(staff_id=staff_id)
    total = advances.aggregate(t=Sum("amount"))["t"] or 0
    return render(request, "finance/advance_list.html", {
        "advances": advances, "total": total, "month": month, "staff_id": staff_id,
        "staff_options": StaffSalaryProfile.objects.filter(is_active=True),
    })


@admin_required
def advance_create(request):
    initial = {"staff": request.GET.get("staff")} if request.GET.get("staff") else None
    return _crud(request, AdvanceForm, title="Record salary advance", back_url="finance:advance_list",
                 success="Advance recorded.", initial=initial, before_save=_set_recorded_by(request),
                 subtitle="Outstanding advances are shown and can be deducted during salary processing.")


@admin_required
def advance_edit(request, pk):
    advance = get_object_or_404(SalaryAdvance, pk=pk)
    return _crud(request, AdvanceForm, advance, title="Edit advance", back_url="finance:advance_list", success="Advance updated.")


# =========================================================================== Salary
def _resolve_period(request):
    year, month = parse_month(request.GET.get("month"))
    cycle = request.GET.get("cycle") or cycle_for_date(today())
    if cycle not in dict(CYCLE_CHOICES):
        cycle = "1"
    start, end = period_for(year, month, cycle)
    return year, month, cycle, start, end


@admin_required
def salary_run(request):
    """Bulk salary run for one period: preview everyone on that cycle and generate drafts."""
    year, month, cycle, start, end = _resolve_period(request)
    pay_cycle = StaffSalaryProfile.PayCycle.MONTHLY if cycle == "M" else StaffSalaryProfile.PayCycle.TEN_DAY
    staff = StaffSalaryProfile.objects.filter(is_active=True, pay_cycle=pay_cycle)
    existing = {r.staff_id: r for r in SalaryRecord.objects.filter(period_start=start, period_end=end)}

    rows = []
    for s in staff:
        record = existing.get(s.pk)
        calc = compute_salary(s, start, end)
        outstanding = s.outstanding_advance(exclude_record=record)
        suggested = min(outstanding, calc.base_amount) if s.auto_deduct_advances else Decimal("0")
        rows.append({"staff": s, "calc": calc, "outstanding": outstanding, "suggested": money(suggested),
                     "net": money(calc.base_amount - suggested), "record": record})

    if request.method == "POST":
        created = 0
        with transaction.atomic():
            for row in rows:
                if row["record"]:
                    continue
                SalaryRecord.objects.create(
                    staff=row["staff"], pay_cycle=row["staff"].pay_cycle, period_start=start, period_end=end,
                    advance_deduction=row["suggested"], created_by=request.user,
                )
                created += 1
        messages.success(request, f"{created} draft salary record(s) created for {describe_period(start, end)}.")
        return redirect(f"{reverse('finance:salary_run')}?month={year:04d}-{month:02d}&cycle={cycle}")

    totals = {
        "base": sum((r["calc"].base_amount for r in rows), Decimal("0")),
        "advance": sum((r["record"].advance_deduction if r["record"] else r["suggested"] for r in rows), Decimal("0")),
        "net": sum((r["record"].net_pay if r["record"] else r["net"] for r in rows), Decimal("0")),
    }
    py, pm = shift_month(year, month, -1)
    ny, nm = shift_month(year, month, 1)
    return render(request, "finance/salary_run.html", {
        "rows": rows, "totals": totals, "start": start, "end": end, "period_label": describe_period(start, end),
        "month": f"{year:04d}-{month:02d}", "cycle": cycle, "cycles": CYCLE_CHOICES,
        "prev_month": f"{py:04d}-{pm:02d}", "next_month": f"{ny:04d}-{nm:02d}",
        "missing": sum(1 for r in rows if not r["record"]),
    })


@admin_required
def salary_create(request, staff_pk):
    """Process salary for one staff member and one period, with advance deduction."""
    staff = get_object_or_404(StaffSalaryProfile, pk=staff_pk)
    year, month, cycle, start, end = _resolve_period(request)
    if staff.pay_cycle == StaffSalaryProfile.PayCycle.MONTHLY and cycle != "M":
        cycle = "M"
        start, end = period_for(year, month, cycle)
    existing = SalaryRecord.objects.filter(staff=staff, period_start=start, period_end=end).first()
    if existing:
        messages.info(request, "A salary record already exists for this period – opened it for editing.")
        return redirect("finance:salary_edit", pk=existing.pk)

    record = SalaryRecord(staff=staff, pay_cycle=staff.pay_cycle, period_start=start, period_end=end, created_by=request.user)
    outstanding = staff.outstanding_advance()
    calc = compute_salary(staff, start, end)
    initial = {"advance_deduction": money(min(outstanding, calc.base_amount)) if staff.auto_deduct_advances else 0,
               "paid_on": today()}
    form = SalaryRecordForm(request.POST or None, instance=record, initial=initial)
    if request.method == "POST" and form.is_valid():
        record = form.save()
        messages.success(request, f"Salary saved: net pay ₹{record.net_pay} ({record.get_status_display()}).")
        return redirect("finance:salary_payslip", pk=record.pk)
    return render(request, "finance/salary_form.html", {
        "staff": staff, "form": form, "calc": calc, "outstanding": outstanding, "record": record,
        "period_label": describe_period(start, end), "picker": PeriodPickerForm(initial={"month": f"{year:04d}-{month:02d}", "cycle": cycle}),
        "advances": staff.advances.all()[:10], "is_new": True,
    })


@admin_required
def salary_edit(request, pk):
    record = get_object_or_404(SalaryRecord.objects.select_related("staff"), pk=pk)
    if record.status == SalaryRecord.Status.PAID:
        messages.info(request, "This salary is already paid. Reopen it to make changes.")
        return redirect("finance:salary_payslip", pk=record.pk)
    form = SalaryRecordForm(request.POST or None, instance=record)
    if request.method == "POST" and form.is_valid():
        record = form.save()
        messages.success(request, f"Salary updated: net pay ₹{record.net_pay}.")
        return redirect("finance:salary_payslip", pk=record.pk)
    calc = compute_salary(record.staff, record.period_start, record.period_end, record.unpaid_leave_days)
    return render(request, "finance/salary_form.html", {
        "staff": record.staff, "form": form, "calc": calc, "record": record,
        "outstanding": record.staff.outstanding_advance(exclude_record=record),
        "period_label": describe_period(record.period_start, record.period_end),
        "advances": record.staff.advances.all()[:10], "is_new": False,
    })


@admin_required
def salary_list(request):
    start, end, month = get_period_params(request)
    records = SalaryRecord.objects.filter(period_end__range=(start, end)).select_related("staff")
    status = request.GET.get("status", "")
    if status:
        records = records.filter(status=status)
    totals = records.aggregate(base=Sum("base_amount"), advance=Sum("advance_deduction"), net=Sum("net_pay"))
    return render(request, "finance/salary_list.html", {
        "records": records, "totals": totals, "month": month, "status": status, "statuses": SalaryRecord.Status.choices,
    })


@admin_required
def salary_payslip(request, pk):
    record = get_object_or_404(SalaryRecord.objects.select_related("staff", "created_by"), pk=pk)
    return render(request, "finance/payslip.html", {
        "record": record, "period_label": describe_period(record.period_start, record.period_end),
        "outstanding_after": record.staff.outstanding_advance(),
    })


@admin_required
@require_POST
def salary_mark_paid(request, pk):
    record = get_object_or_404(SalaryRecord, pk=pk)
    record.status = SalaryRecord.Status.PAID
    record.paid_on = record.paid_on or today()
    record.save()
    messages.success(request, f"Marked paid: {record.staff} ₹{record.net_pay}.")
    return redirect(request.POST.get("back") == "run" and f"{reverse('finance:salary_run')}?month={record.period_start:%Y-%m}&cycle={_cycle_of(record)}"
                    or reverse("finance:salary_payslip", kwargs={"pk": record.pk}))


@admin_required
@require_POST
def salary_reopen(request, pk):
    record = get_object_or_404(SalaryRecord, pk=pk)
    record.status = SalaryRecord.Status.DRAFT
    record.save()
    messages.info(request, "Salary reopened as draft – amounts will be recalculated on save.")
    return redirect("finance:salary_edit", pk=record.pk)


def _cycle_of(record):
    if record.pay_cycle == StaffSalaryProfile.PayCycle.MONTHLY:
        return "M"
    return cycle_for_date(record.period_start)


# =========================================================================== Raw materials
@admin_required
def material_list(request):
    start, end, month = get_period_params(request)
    materials = RawMaterial.objects.all()
    entries = RawMaterialStockEntry.objects.filter(date__range=(start, end)).select_related("material")
    material_id = request.GET.get("material", "")
    if material_id:
        entries = entries.filter(material_id=material_id)
    totals_by_material = (
        RawMaterialStockEntry.objects.filter(date__range=(start, end))
        .values("material__name", "unit").annotate(qty=Sum("quantity"), amount=Sum("total_cost")).order_by("material__name")
    )
    total = entries.aggregate(t=Sum("total_cost"))["t"] or 0
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    return render(request, "finance/material_list.html", {
        "materials": materials, "page_obj": page, "totals_by_material": totals_by_material, "total": total,
        "month": month, "material_id": material_id,
    })


@admin_required
def material_create(request):
    return _crud(request, RawMaterialForm, title="Add raw material / stock item", back_url="finance:material_list", success="Material added.")


@admin_required
def material_edit(request, pk):
    material = get_object_or_404(RawMaterial, pk=pk)
    return _crud(request, RawMaterialForm, material, title=f"Edit · {material}", back_url="finance:material_list", success="Material updated.")


@admin_required
def stock_entry_create(request):
    initial = {"material": request.GET.get("material")} if request.GET.get("material") else None
    return _crud(request, StockEntryForm, title="Log incoming stock", back_url="finance:material_list",
                 success="Stock inward logged.", initial=initial, before_save=_set_recorded_by(request),
                 subtitle="Maida, oil, sugar, salt and other inward stock. Cost flows into the P&L as raw material expense.")


@admin_required
def stock_entry_edit(request, pk):
    entry = get_object_or_404(RawMaterialStockEntry, pk=pk)
    return _crud(request, StockEntryForm, entry, title="Edit stock entry", back_url="finance:material_list", success="Stock entry updated.")


# =========================================================================== Expenses & vehicles
@admin_required
def expense_list(request):
    start, end, month = get_period_params(request)
    expenses = ExpenseEntry.objects.filter(date__range=(start, end)).select_related("vehicle")
    group = request.GET.get("group", "")
    vehicle_id = request.GET.get("vehicle", "")
    if group in ExpenseEntry.GROUPS:
        expenses = expenses.filter(category__in=ExpenseEntry.GROUPS[group])
    if vehicle_id:
        expenses = expenses.filter(vehicle_id=vehicle_id)
    group_totals = []
    base = ExpenseEntry.objects.filter(date__range=(start, end))
    for key, cats in ExpenseEntry.GROUPS.items():
        group_totals.append((key, ExpenseEntry.GROUP_LABELS[key], base.filter(category__in=cats).aggregate(t=Sum("amount"))["t"] or 0))
    vehicle_totals = base.exclude(vehicle=None).values("vehicle__name", "vehicle__registration_no").annotate(t=Sum("amount")).order_by("-t")
    page = Paginator(expenses, 50).get_page(request.GET.get("page"))
    return render(request, "finance/expense_list.html", {
        "page_obj": page, "total": expenses.aggregate(t=Sum("amount"))["t"] or 0, "group_totals": group_totals,
        "vehicle_totals": vehicle_totals, "month": month, "group": group, "vehicle_id": vehicle_id,
        "vehicles": Vehicle.objects.all(),
    })


@admin_required
def expense_create(request):
    return _crud(request, ExpenseForm, title="Add expense", back_url="finance:expense_list", success="Expense recorded.",
                 before_save=_set_recorded_by(request),
                 subtitle="Fuel (petrol/CNG), vehicle maintenance and other operational costs – separate from raw material stock.")


@admin_required
def expense_edit(request, pk):
    expense = get_object_or_404(ExpenseEntry, pk=pk)
    return _crud(request, ExpenseForm, expense, title="Edit expense", back_url="finance:expense_list", success="Expense updated.")


@admin_required
def vehicle_create(request):
    return _crud(request, VehicleForm, title="Add vehicle", back_url="finance:expense_list", success="Vehicle added.")


@admin_required
def vehicle_edit(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk)
    return _crud(request, VehicleForm, vehicle, title=f"Edit · {vehicle}", back_url="finance:expense_list", success="Vehicle updated.")


# =========================================================================== Income
@admin_required
def income_list(request):
    start, end, month = get_period_params(request)
    entries = IncomeEntry.objects.filter(date__range=(start, end))
    return render(request, "finance/income_list.html", {
        "entries": entries, "total": entries.aggregate(t=Sum("amount"))["t"] or 0, "month": month,
    })


@admin_required
def income_create(request):
    return _crud(request, IncomeForm, title="Add other income", back_url="finance:income_list", success="Income recorded.",
                 before_save=_set_recorded_by(request),
                 subtitle="Delivery sales are counted automatically – use this for any other inflow.")


@admin_required
def income_edit(request, pk):
    entry = get_object_or_404(IncomeEntry, pk=pk)
    return _crud(request, IncomeForm, entry, title="Edit income", back_url="finance:income_list", success="Income updated.")


# =========================================================================== P&L
@admin_required
def profit_loss(request):
    start, end, month = get_period_params(request)
    summary = financial_summary(start, end)
    series = daily_series(start, end)
    prev = next_ = None
    if month:
        y, m = parse_month(month)
        py, pm = shift_month(y, m, -1)
        ny, nm = shift_month(y, m, 1)
        prev, next_ = f"{py:04d}-{pm:02d}", f"{ny:04d}-{nm:02d}"
    breakdown = [
        {"label": "Raw materials", "value": float(summary["raw_material_total"])},
        *[{"label": label, "value": float(v)} for label, v in summary["expense_groups"]],
        {"label": "Salaries", "value": float(summary["salary_cost"])},
    ]
    return render(request, "finance/pnl.html", {
        "s": summary, "month": month, "prev_month": prev, "next_month": next_,
        "series_json": json.dumps(series), "breakdown_json": json.dumps(breakdown),
    })
