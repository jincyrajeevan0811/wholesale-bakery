"""Template helpers available in every template (registered as a builtin)."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.http import urlencode

register = template.Library()


def _indian_group(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def _format(value, decimals):
    try:
        number = Decimal(str(value if value not in (None, "") else 0))
    except (InvalidOperation, ValueError, TypeError):
        return None
    negative = number < 0
    quant = Decimal(1) if decimals == 0 else Decimal(1).scaleb(-decimals)
    number = abs(number).quantize(quant, rounding=ROUND_HALF_UP)
    text = f"{number:.{decimals}f}"
    whole, _, frac = text.partition(".")
    out = _indian_group(whole) + (f".{frac}" if frac else "")
    return ("-" if negative else "") + out


@register.filter
def inr(value, decimals=2):
    """1234567.5 -> ₹12,34,567.50 (Indian digit grouping)."""
    out = _format(value, int(decimals))
    if out is None:
        return value
    if out.startswith("-"):
        return "−₹" + out[1:]
    return "₹" + out


@register.filter
def num(value, decimals=0):
    """Indian-grouped number without currency: 125000 -> 1,25,000."""
    out = _format(value, int(decimals))
    return value if out is None else out


@register.filter
def pkts(total_pieces, pieces_per_packet):
    """260, 25 -> '10 pkt + 10 pcs'."""
    try:
        total, ppp = int(total_pieces or 0), int(pieces_per_packet or 0)
    except (TypeError, ValueError):
        return ""
    if ppp <= 0:
        return f"{total} pcs"
    sign = "−" if total < 0 else ""
    packets, loose = divmod(abs(total), ppp)
    return f"{sign}{packets} pkt" + (f" + {loose} pcs" if loose else "")


@register.filter
def percent_of(value, total):
    try:
        value, total = float(value or 0), float(total or 0)
    except (TypeError, ValueError):
        return 0
    return round(value * 100 / total) if total else 0


@register.filter
def absval(value):
    try:
        return abs(value)
    except TypeError:
        return value


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def field_type(bound_field):
    return bound_field.field.widget.__class__.__name__


@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """Rebuild the current query string with some keys replaced: {% qs page=2 %}."""
    request = context.get("request")
    params = request.GET.copy() if request else {}
    for key, value in kwargs.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = str(value)
    encoded = params.urlencode() if hasattr(params, "urlencode") else urlencode(params)
    return f"?{encoded}" if encoded else "?"


@register.simple_tag(takes_context=True)
def active(context, *prefixes):
    """Return 'active' when the current URL namespace/name matches one of the prefixes."""
    request = context.get("request")
    match = getattr(request, "resolver_match", None)
    if not match:
        return ""
    current = f"{match.namespace}:{match.url_name}" if match.namespace else match.url_name
    return "active" if any(current == p or (p.endswith(":") and current.startswith(p)) for p in prefixes) else ""


@register.simple_tag
def icon(name, extra_class=""):
    """Inline SVG icon from the sprite: {% icon "truck" %}."""
    return format_html(
        '<svg class="i {}" aria-hidden="true"><use href="{}#{}"></use></svg>', extra_class, static("img/icons.svg"), name
    )
