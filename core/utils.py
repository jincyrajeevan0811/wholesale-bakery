"""Small shared helpers: date parsing, month ranges, money rounding."""
import calendar
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

TWO_PLACES = Decimal("0.01")


def money(value) -> Decimal:
    """Round any number to 2 decimal places (banker-safe HALF_UP)."""
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def today():
    return timezone.localdate()


def parse_date(value, default=None):
    if not value:
        return default
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError:
        return default


def get_date_param(request, name="date", default=None):
    """Read ?date=YYYY-MM-DD from the request, falling back to today."""
    return parse_date(request.GET.get(name), default or today())


def month_bounds(year: int, month: int):
    last_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, 1), dt.date(year, month, last_day)


def parse_month(value, default=None):
    """Parse 'YYYY-MM' into (year, month). Defaults to the current month."""
    if value:
        try:
            year, month = (int(part) for part in str(value).split("-")[:2])
            if 1 <= month <= 12:
                return year, month
        except (TypeError, ValueError):
            pass
    if default:
        return default
    current = today()
    return current.year, current.month


def get_period_params(request):
    """
    Resolve a reporting period from the query string.

    Supports ?month=YYYY-MM (default: current month) or an explicit
    ?start=YYYY-MM-DD&end=YYYY-MM-DD range. Returns (start, end, month_str).
    """
    start = parse_date(request.GET.get("start"))
    end = parse_date(request.GET.get("end"))
    if start and end:
        if start > end:
            start, end = end, start
        return start, end, ""
    year, month = parse_month(request.GET.get("month"))
    start, end = month_bounds(year, month)
    return start, end, f"{year:04d}-{month:02d}"


def daterange(start, end):
    current = start
    while current <= end:
        yield current
        current += dt.timedelta(days=1)


def shift_month(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1
