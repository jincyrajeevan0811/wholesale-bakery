"""Daily bill generation and dispatch (the 1:00 AM job)."""
import logging
from decimal import Decimal
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from catalog.models import Shop
from delivery.models import DeliveryLog

from .dispatch import DispatchOutcome, get_backend, normalize_phone
from .models import BillDispatch, ShopBill, ShopBillLine

logger = logging.getLogger("billing")


def make_bill_no(shop, bill_date):
    return f"{settings.BAKERY['BILL_PREFIX']}-{bill_date:%Y%m%d}-{shop.pk:04d}"


def build_message(bill, logs):
    cfg = settings.BAKERY
    lines = [
        f"*{cfg['COMPANY_NAME']} – Daily Bill*",
        f"Bill No: {bill.bill_no}",
        f"Shop: {bill.shop.name}",
        f"Date: {bill.bill_date:%d %b %Y}",
        "",
    ]
    for line in bill.lines.select_related("product"):
        qty = f"{line.packets} pkt" + (f" + {line.loose_pieces} pcs" if line.loose_pieces else "")
        lines.append(f"*{line.product.name}*: {qty} ({line.total_pieces} pcs) – ₹{line.amount:,.2f}")
        for log in logs:
            if log.product_id == line.product_id:
                lines.append(f"   • {timezone.localtime(log.created_at):%I:%M %p} – {log.display_quantity}")
    lines += [
        "",
        f"Deliveries: {bill.delivery_count}",
        f"*Total: ₹{bill.total_amount:,.2f}*",
        "",
        "Thank you for your business!",
    ]
    if cfg.get("COMPANY_PHONE"):
        lines.append(f"Queries: {cfg['COMPANY_PHONE']}")
    return "\n".join(lines)


@transaction.atomic
def generate_bill(shop, bill_date):
    """Create or refresh the bill for `shop` on `bill_date`. Returns None if nothing was delivered."""
    logs = list(
        DeliveryLog.objects.valid().on(bill_date).filter(shop=shop).select_related("product").order_by("created_at")
    )
    if not logs:
        ShopBill.objects.filter(shop=shop, bill_date=bill_date, dispatches__isnull=True).delete()
        return None

    bill, _ = ShopBill.objects.get_or_create(
        shop=shop, bill_date=bill_date, defaults={"bill_no": make_bill_no(shop, bill_date)}
    )
    bill.lines.all().delete()
    per_product = {}
    for log in logs:
        row = per_product.setdefault(log.product_id, {
            "product": log.product, "delivery_count": 0, "packets": 0, "loose_pieces": 0,
            "total_pieces": 0, "amount": Decimal("0"),
        })
        row["delivery_count"] += 1
        row["packets"] += log.packets
        row["loose_pieces"] += log.loose_pieces
        row["total_pieces"] += log.total_pieces
        row["amount"] += log.amount
    ShopBillLine.objects.bulk_create([ShopBillLine(bill=bill, **row) for row in per_product.values()])

    bill.delivery_count = len(logs)
    bill.total_packets = sum(r["packets"] for r in per_product.values())
    bill.total_loose_pieces = sum(r["loose_pieces"] for r in per_product.values())
    bill.total_pieces = sum(r["total_pieces"] for r in per_product.values())
    bill.total_amount = sum((r["amount"] for r in per_product.values()), Decimal("0"))
    bill.message_text = build_message(bill, logs)
    if not bill.dispatches.exists():
        bill.status = ShopBill.Status.GENERATED
    bill.save()
    return bill


def recipients_for(shop):
    recipients = []
    if shop.send_bill_to_group and shop.whatsapp_group_id:
        recipients.append((BillDispatch.Channel.WHATSAPP_GROUP, shop.whatsapp_group_id))
    if shop.send_bill_to_phones:
        for contact in shop.contacts.all():
            if contact.receives_bill:
                channel = BillDispatch.Channel.WHATSAPP_PHONE if contact.is_whatsapp else BillDispatch.Channel.SMS
                recipients.append((channel, contact.phone))
    return recipients


def dispatch_bill(bill, backend=None):
    backend = backend or get_backend()
    recipients = recipients_for(bill.shop)
    if not recipients:
        bill.status = ShopBill.Status.NO_RECIPIENT
        bill.save(update_fields=["status", "updated_at"])
        return bill

    outcomes = []
    for channel, recipient in recipients:
        try:
            outcome = backend.send(channel=channel, recipient=recipient, message=bill.message_text, bill=bill)
        except Exception as exc:  # never let one shop break the nightly run
            logger.exception("Dispatch error for %s", bill.bill_no)
            outcome = DispatchOutcome(DispatchOutcome.FAILED, f"Unexpected error: {exc}")
        BillDispatch.objects.create(
            bill=bill, channel=channel, recipient=recipient, backend=backend.name,
            status=outcome.status, detail=outcome.detail,
        )
        outcomes.append(outcome)

    statuses = {o.status for o in outcomes}
    if statuses == {DispatchOutcome.SENT}:
        bill.status = ShopBill.Status.SENT
    elif DispatchOutcome.SENT in statuses:
        bill.status = ShopBill.Status.PARTIAL
    elif statuses <= {DispatchOutcome.LOGGED, DispatchOutcome.SKIPPED} and DispatchOutcome.LOGGED in statuses:
        bill.status = ShopBill.Status.LOGGED
    else:
        bill.status = ShopBill.Status.FAILED
    bill.last_dispatched_at = timezone.now()
    bill.save(update_fields=["status", "last_dispatched_at", "updated_at"])
    return bill


def run_daily_billing(bill_date, *, send=True, resend=False, shops=None):
    """
    Generate (and optionally send) bills for every shop that received deliveries on `bill_date`.
    Returns a summary dict used by the management command and the admin screen.
    """
    shop_ids = DeliveryLog.objects.valid().on(bill_date).order_by().values_list("shop_id", flat=True).distinct()
    shop_qs = Shop.objects.filter(pk__in=shop_ids).prefetch_related("contacts")
    if shops is not None:
        shop_qs = shop_qs.filter(pk__in=[s.pk for s in shops])
    summary = {"date": bill_date, "generated": 0, "sent": 0, "skipped": 0, "failed": 0, "bills": []}
    backend = get_backend() if send else None
    for shop in shop_qs:
        bill = generate_bill(shop, bill_date)
        if not bill:
            continue
        summary["generated"] += 1
        summary["bills"].append(bill)
        if not send:
            continue
        if not shop.auto_billing and shops is None:
            summary["skipped"] += 1
            continue
        already_sent = bill.status in (ShopBill.Status.SENT, ShopBill.Status.LOGGED, ShopBill.Status.PARTIAL)
        if already_sent and not resend:
            summary["skipped"] += 1
            continue
        dispatch_bill(bill, backend)
        if bill.status in (ShopBill.Status.FAILED, ShopBill.Status.NO_RECIPIENT):
            summary["failed"] += 1
        else:
            summary["sent"] += 1
    return summary


def whatsapp_share_links(bill):
    """wa.me links so an admin can send a bill manually from their own phone."""
    text = quote(bill.message_text)
    links = [(f"{c.name or 'Contact'} · {c.phone}", f"https://wa.me/{normalize_phone(c.phone)}?text={text}")
             for c in bill.shop.contacts.all()]
    links.append(("Choose chat…", f"https://wa.me/?text={text}"))
    return links
