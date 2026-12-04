"""
Core business-rule tests. Run with:  python manage.py test
"""
import datetime as dt
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from billing.models import ShopBill
from billing.services import run_daily_billing
from catalog.models import Product, Shop, ShopContact
from delivery.models import DeliveryLog
from finance.models import SalaryAdvance, SalaryRecord, StaffSalaryProfile
from finance.services import compute_salary, period_for
from production.models import MasterTarget, ProductionLog
from stock.models import DailyReconciliation

User = get_user_model()
DAY = dt.date(2026, 12, 1)


class BakeryTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("boss", password="pass12345", role=User.Role.ADMIN)
        cls.master = User.objects.create_user("m1", password="pass12345", role=User.Role.MASTER)
        cls.boy = User.objects.create_user("d1", password="pass12345", role=User.Role.DELIVERY)
        cls.rumali = Product.objects.create(
            name="Rumali Roti", pieces_per_packet=25, price_per_packet=Decimal("100"),
            price_per_piece=Decimal("4"), is_default=True,
        )
        cls.shop = Shop.objects.create(name="Lassi Magic", area="MG Road", whatsapp_group_id="grp-1")
        ShopContact.objects.create(shop=cls.shop, phone="+91 98470 00001")


class ProductMathTests(BakeryTestCase):
    def test_packets_plus_loose_to_pieces(self):
        self.assertEqual(self.rumali.to_pieces(10, 10), 260)
        self.assertEqual(self.rumali.split_pieces(260), (10, 10))
        self.assertEqual(self.rumali.format_pieces(260), "10 pkt + 10 pcs")

    def test_price(self):
        self.assertEqual(self.rumali.price_for(10, 10), Decimal("1040.00"))


class DeliveryTests(BakeryTestCase):
    def test_total_and_snapshot(self):
        log = DeliveryLog.objects.create(shop=self.shop, product=self.rumali, delivery_boy=self.boy,
                                         delivery_date=DAY, packets=10, loose_pieces=10)
        self.assertEqual(log.total_pieces, 260)
        self.assertEqual(log.amount, Decimal("1040.00"))
        # A later price change must not rewrite history.
        self.rumali.price_per_packet = Decimal("120")
        self.rumali.save()
        log.note = "edited"
        log.save()
        self.assertEqual(log.amount, Decimal("1040.00"))

    def test_multiple_drops_aggregate_per_shop(self):
        for packets in (2, 2):
            DeliveryLog.objects.create(shop=self.shop, product=self.rumali, delivery_boy=self.boy,
                                       delivery_date=DAY, packets=packets)
        row = DeliveryLog.objects.valid().on(DAY).per_shop()[0]
        self.assertEqual((row["drops"], row["packets"], row["pieces"]), (2, 4, 100))


class ReconciliationTests(BakeryTestCase):
    def test_shortage(self):
        ProductionLog.objects.create(master=self.master, product=self.rumali, production_date=DAY,
                                     quantity_pieces=1500, proof_note="batch")
        ProductionLog.objects.create(master=self.master, product=self.rumali, production_date=DAY,
                                     quantity_pieces=100, proof_note="rejected", status="rejected")
        DeliveryLog.objects.create(shop=self.shop, product=self.rumali, delivery_boy=self.boy,
                                   delivery_date=DAY, packets=40, loose_pieces=10)  # 1010 pcs
        rec = DailyReconciliation(date=DAY, product=self.rumali, opening_pieces=50,
                                  closing_packets=20, closing_loose_pieces=15)  # 515 pcs
        rec.pull_live_totals()
        rec.save()
        self.assertEqual(rec.produced_pieces, 1500)          # rejected excluded
        self.assertEqual(rec.delivered_pieces, 1010)
        self.assertEqual(rec.expected_closing_pieces, 540)   # 50 + 1500 − 1010
        self.assertEqual(rec.shortage_pieces, 25)            # 540 − 515
        self.assertEqual(rec.status, "shortage")


class TargetTests(BakeryTestCase):
    def test_target_snapshot_on_log(self):
        MasterTarget.objects.create(master=self.master, product=self.rumali, target_pieces=1500,
                                    effective_from=DAY - dt.timedelta(days=5))
        log = ProductionLog.objects.create(master=self.master, product=self.rumali, production_date=DAY,
                                           quantity_pieces=700, proof_note="x")
        self.assertEqual(log.target_pieces_snapshot, 1500)


class SalaryTests(BakeryTestCase):
    def test_eleven_day_cycle_in_31_day_month(self):
        staff = StaffSalaryProfile.objects.create(full_name="A", monthly_salary=Decimal("31000"))
        start, end = period_for(2026, 12, "3")
        calc = compute_salary(staff, start, end)
        self.assertEqual(calc.period_days, 11)
        self.assertEqual(calc.base_amount, Decimal("11000.00"))

    def test_advance_deduction_and_outstanding(self):
        staff = StaffSalaryProfile.objects.create(full_name="B", monthly_salary=Decimal("30000"))
        SalaryAdvance.objects.create(staff=staff, amount=Decimal("2500"), note="festival")
        start, end = period_for(2026, 11, "1")
        record = SalaryRecord.objects.create(staff=staff, pay_cycle=staff.pay_cycle, period_start=start,
                                             period_end=end, advance_deduction=Decimal("2000"))
        self.assertEqual(record.base_amount, Decimal("10000.00"))
        self.assertEqual(record.net_pay, Decimal("8000.00"))
        self.assertEqual(staff.outstanding_advance(), Decimal("500.00"))


class BillingTests(BakeryTestCase):
    def test_nightly_billing(self):
        DeliveryLog.objects.create(shop=self.shop, product=self.rumali, delivery_boy=self.boy, delivery_date=DAY, packets=2)
        DeliveryLog.objects.create(shop=self.shop, product=self.rumali, delivery_boy=self.boy, delivery_date=DAY, packets=2)
        summary = run_daily_billing(DAY, send=True)
        bill = ShopBill.objects.get(shop=self.shop, bill_date=DAY)
        self.assertEqual(summary["generated"], 1)
        self.assertEqual(bill.total_packets, 4)
        self.assertEqual(bill.total_amount, Decimal("400.00"))
        self.assertEqual(bill.dispatches.count(), 2)  # group + phone
        self.assertEqual(bill.status, ShopBill.Status.LOGGED)  # console backend in tests


class AccessTests(BakeryTestCase):
    def test_role_screens(self):
        self.client.login(username="m1", password="pass12345")
        self.assertRedirects(self.client.get(reverse("core:home")), reverse("production:master_home"))
        self.assertEqual(self.client.get(reverse("delivery:home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("core:dashboard")).status_code, 403)

        self.client.login(username="d1", password="pass12345")
        self.assertEqual(self.client.get(reverse("delivery:home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("production:master_home")).status_code, 403)

    def test_admin_pages_render(self):
        self.client.login(username="boss", password="pass12345")
        for name in ["core:dashboard", "production:log_list", "production:target_list", "delivery:summary",
                     "stock:reconcile", "stock:list", "billing:list", "catalog:product_list", "catalog:shop_list",
                     "accounts:user_list", "finance:pnl", "finance:salary_run", "finance:salary_list",
                     "finance:staff_list", "finance:advance_list", "finance:material_list",
                     "finance:expense_list", "finance:income_list"]:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_delivery_boy_can_record(self):
        self.client.login(username="d1", password="pass12345")
        response = self.client.post(reverse("delivery:home"), {
            "shop": self.shop.pk, "product": self.rumali.pk, "packets": 10, "loose_pieces": 10, "note": "",
        })
        self.assertEqual(response.status_code, 302)
        log = DeliveryLog.objects.get()
        self.assertEqual(log.total_pieces, 260)
        self.assertEqual(log.changes.count(), 1)


class DeploymentTests(BakeryTestCase):
    def test_cron_requires_secret(self):
        import os
        from unittest import mock

        url = reverse("billing:cron_daily")
        with mock.patch.dict(os.environ, {"CRON_SECRET": "s3cret"}):
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.get(url, HTTP_AUTHORIZATION="Bearer wrong").status_code, 403)
            ok = self.client.get(url, HTTP_AUTHORIZATION="Bearer s3cret")
            self.assertEqual(ok.status_code, 200)
            self.assertIn("generated", ok.json())

    def test_database_storage_roundtrip(self):
        from django.core.files.base import ContentFile

        from core.storage import DatabaseStorage

        storage = DatabaseStorage()
        name = storage.save("proofs/test.jpg", ContentFile(b"abc123"))
        self.assertTrue(storage.exists(name))
        self.assertEqual(storage.size(name), 6)
        with storage.open(name) as fh:
            self.assertEqual(fh.read(), b"abc123")
        storage.delete(name)
        self.assertFalse(storage.exists(name))
