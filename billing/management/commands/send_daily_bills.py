"""
Nightly billing job. Schedule it for 1:00 AM, e.g. with cron:

    0 1 * * *  cd /srv/wholesale-bakery && ./venv/bin/python manage.py send_daily_bills >> logs/billing.log 2>&1

By default it bills *yesterday* (the business day that just ended).
"""
import datetime as dt

from django.core.management.base import BaseCommand, CommandError

from billing.services import run_daily_billing
from core.utils import parse_date, today


class Command(BaseCommand):
    help = "Aggregate each shop's deliveries for a day, generate bills and send them via WhatsApp/SMS."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Business date to bill (YYYY-MM-DD). Default: yesterday.")
        parser.add_argument("--dry-run", action="store_true", help="Generate bills but do not send anything.")
        parser.add_argument("--resend", action="store_true", help="Send again even if already sent.")

    def handle(self, *args, **options):
        if options["date"]:
            bill_date = parse_date(options["date"])
            if not bill_date:
                raise CommandError("--date must be YYYY-MM-DD")
        else:
            bill_date = today() - dt.timedelta(days=1)

        summary = run_daily_billing(bill_date, send=not options["dry_run"], resend=options["resend"])
        for bill in summary["bills"]:
            self.stdout.write(f"  {bill.bill_no:<22} {bill.shop.name:<30} ₹{bill.total_amount:>10,.2f}  {bill.get_status_display()}")
        self.stdout.write(self.style.SUCCESS(
            f"Billing for {bill_date:%d %b %Y}: {summary['generated']} generated, {summary['sent']} dispatched, "
            f"{summary['skipped']} skipped, {summary['failed']} failed."
        ))
