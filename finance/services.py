"""
Salary-cycle maths and the profit & loss summary.

10-day cycle periods in a month:
    cycle 1 : 1st – 10th          (10 days)
    cycle 2 : 11th – 20th         (10 days)
    cycle 3 : 21st – last day     (8/9/10 days, or 11 days in a 31-day month)

Pay for a period:
    • daily rate set  -> daily_rate × payable days
    • otherwise       -> monthly_salary ÷ days_in_month × payable days
    • a full calendar month on the monthly cycle pays exactly monthly_salary
    payable days = period days (− the 31st if the profile does not pay it) − unpaid leave
"""
import calendar
import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Sum

from core.utils import daterange, money

CYCLE_CHOICES = [("1", "Cycle 1 (1–10)"), ("2", "Cycle 2 (11–20)"), ("3", "Cycle 3 (21–end)"), ("M", "Full month")]


def days_in_month(year, month):
    return calendar.monthrange(year, month)[1]


def ten_day_periods(year, month):
    last = days_in_month(year, month)
    return [
        (dt.date(year, month, 1), dt.date(year, month, 10)),
        (dt.date(year, month, 11), dt.date(year, month, 20)),
        (dt.date(year, month, 21), dt.date(year, month, last)),
    ]


def period_for(year, month, cycle):
    """cycle: '1', '2', '3' for 10-day cycles or 'M' for the whole month."""
    if cycle == "M":
        return dt.date(year, month, 1), dt.date(year, month, days_in_month(year, month))
    return ten_day_periods(year, month)[int(cycle) - 1]


def cycle_for_date(date):
    return "1" if date.day <= 10 else "2" if date.day <= 20 else "3"


def describe_period(start, end):
    days = (end - start).days + 1
    label = f"{start:%d %b} – {end:%d %b %Y} ({days} days)"
    if days == 11:
        label += " · 31-day month adjustment"
    return label


@dataclass
class SalaryComputation:
    period_start: dt.date
    period_end: dt.date
    period_days: int
    payable_days: Decimal
    days_in_month: int
    daily_rate: Decimal
    base_amount: Decimal
    notes: list = field(default_factory=list)


def compute_salary(profile, start, end, unpaid_leave_days=0):
    from .models import StaffSalaryProfile

    unpaid = Decimal(str(unpaid_leave_days or 0))
    dim = days_in_month(start.year, start.month)
    period_days = (end - start).days + 1
    payable = Decimal(period_days)
    notes = []

    is_ten_day = profile.pay_cycle == StaffSalaryProfile.PayCycle.TEN_DAY
    if is_ten_day and end.day == 31:
        if profile.pay_31st_day:
            notes.append("31-day month: final cycle paid for 11 days")
        else:
            payable -= 1
            notes.append("31st day not paid (profile setting)")

    full_month = start.day == 1 and end.day == dim and start.month == end.month
    if profile.daily_rate:
        daily = Decimal(profile.daily_rate)
        notes.append(f"Daily rate ₹{daily}")
    else:
        daily = Decimal(profile.monthly_salary) / Decimal(dim)
        notes.append(f"₹{profile.monthly_salary}/month ÷ {dim} days")

    if not profile.daily_rate and full_month and not is_ten_day:
        base = Decimal(profile.monthly_salary) - daily * unpaid
    else:
        base = daily * (payable - unpaid)
    if unpaid:
        notes.append(f"{unpaid} unpaid day(s) deducted")

    return SalaryComputation(
        period_start=start, period_end=end, period_days=period_days, payable_days=max(payable - unpaid, Decimal("0")),
        days_in_month=dim, daily_rate=money(daily), base_amount=max(money(base), Decimal("0.00")), notes=notes,
    )


# --------------------------------------------------------------------------- P&L
def financial_summary(start, end):
    """Sales vs income, expenses (raw material + operational) and salaries for a period."""
    from delivery.models import DeliveryLog

    from .models import ExpenseEntry, IncomeEntry, RawMaterialStockEntry, SalaryAdvance, SalaryRecord

    deliveries = DeliveryLog.objects.valid().filter(delivery_date__range=(start, end))
    sales = deliveries.aggregate(t=Sum("amount"), pieces=Sum("total_pieces"))
    total_sales = money(sales["t"])
    other_income = money(IncomeEntry.objects.filter(date__range=(start, end)).aggregate(t=Sum("amount"))["t"])

    raw = RawMaterialStockEntry.objects.filter(date__range=(start, end))
    raw_total = money(raw.aggregate(t=Sum("total_cost"))["t"])
    expenses = ExpenseEntry.objects.filter(date__range=(start, end))
    group_totals = {}
    for group, cats in ExpenseEntry.GROUPS.items():
        group_totals[group] = money(expenses.filter(category__in=cats).aggregate(t=Sum("amount"))["t"])
    operational_total = money(sum(group_totals.values(), Decimal("0")))

    salaries = SalaryRecord.objects.filter(period_end__range=(start, end))
    salary_paid = money(salaries.filter(status=SalaryRecord.Status.PAID).aggregate(t=Sum("net_pay"))["t"])
    salary_due = money(salaries.filter(status=SalaryRecord.Status.DRAFT).aggregate(t=Sum("net_pay"))["t"])
    advance_recovered = money(salaries.aggregate(t=Sum("advance_deduction"))["t"])
    # Salary cost = net pay + advance recovered (the advance was the earlier part of the same salary).
    salary_cost = money(salary_paid + salary_due + advance_recovered)
    advances_given = money(SalaryAdvance.objects.filter(date__range=(start, end)).aggregate(t=Sum("amount"))["t"])

    total_income = money(total_sales + other_income)
    total_expenses = money(raw_total + operational_total)
    net = money(total_income - total_expenses - salary_cost)

    return {
        "start": start, "end": end,
        "total_sales": total_sales, "pieces_sold": sales["pieces"] or 0,
        "other_income": other_income, "total_income": total_income,
        "raw_material_total": raw_total, "operational_total": operational_total,
        "expense_groups": [(ExpenseEntry.GROUP_LABELS[g], v) for g, v in group_totals.items()],
        "total_expenses": total_expenses,
        "salary_paid": salary_paid, "salary_due": salary_due, "salary_net": money(salary_paid + salary_due), "advance_recovered": advance_recovered,
        "salary_cost": salary_cost, "advances_given": advances_given,
        "total_outflow": money(total_expenses + salary_cost),
        "net": net, "is_profit": net >= 0,
        "margin": round(float(net) * 100 / float(total_income), 1) if total_income else None,
        "sales_by_product": deliveries.values("product__name").annotate(amount=Sum("amount"), pieces=Sum("total_pieces")).order_by("-amount"),
        "sales_by_shop": deliveries.values("shop__name").annotate(amount=Sum("amount"), pieces=Sum("total_pieces")).order_by("-amount")[:10],
        "raw_by_material": raw.values("material__name", "unit").annotate(qty=Sum("quantity"), amount=Sum("total_cost")).order_by("-amount"),
        "expense_by_category": [
            (ExpenseEntry.Category(row["category"]).label, row["amount"])
            for row in expenses.values("category").annotate(amount=Sum("amount")).order_by("-amount")
        ],
    }


def daily_series(start, end):
    """Day-by-day sales vs spend for charts."""
    from delivery.models import DeliveryLog

    from .models import ExpenseEntry, RawMaterialStockEntry

    sales = dict(
        DeliveryLog.objects.valid().filter(delivery_date__range=(start, end))
        .values_list("delivery_date").annotate(t=Sum("amount"))
    )
    spend = {}
    for d, t in ExpenseEntry.objects.filter(date__range=(start, end)).values_list("date").annotate(t=Sum("amount")):
        spend[d] = spend.get(d, 0) + float(t or 0)
    for d, t in RawMaterialStockEntry.objects.filter(date__range=(start, end)).values_list("date").annotate(t=Sum("total_cost")):
        spend[d] = spend.get(d, 0) + float(t or 0)
    labels, sales_values, spend_values = [], [], []
    for d in daterange(start, end):
        labels.append(d.strftime("%d %b"))
        sales_values.append(float(sales.get(d) or 0))
        spend_values.append(round(spend.get(d, 0), 2))
    return {"labels": labels, "sales": sales_values, "spend": spend_values}
