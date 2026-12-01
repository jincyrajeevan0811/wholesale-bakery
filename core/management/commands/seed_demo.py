"""
Create starter data: users for every role, products, shops, targets,
raw materials, vehicles and salary profiles. Optionally add a week of
sample production/deliveries so dashboards have something to show.

    python manage.py seed_demo                # base data only
    python manage.py seed_demo --sample-data  # + 7 days of sample activity
"""
import datetime as dt
import random
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from catalog.models import Product, Shop, ShopContact
from core.utils import today
from delivery.models import DeliveryChange, DeliveryLog
from finance.models import ExpenseEntry, RawMaterial, RawMaterialStockEntry, SalaryAdvance, StaffSalaryProfile, Vehicle
from production.models import MasterTarget, ProductionLog

User = get_user_model()
DEMO_PASSWORD = "bakery@123"


class Command(BaseCommand):
    help = "Seed demo users, products, shops and (optionally) a week of sample activity."

    def add_arguments(self, parser):
        parser.add_argument("--sample-data", action="store_true", help="Also create 7 days of production/deliveries.")

    @transaction.atomic
    def handle(self, *args, **options):
        admin = self._user("admin", "Owner", "", User.Role.ADMIN, superuser=True)
        masters = [self._user(f"master{i}", f"Master {i}", "", User.Role.MASTER) for i in range(1, 7)]
        boys = [self._user(f"delivery{i}", f"Delivery Boy {i}", "", User.Role.DELIVERY) for i in range(1, 3)]

        rumali, _ = Product.objects.get_or_create(name="Rumali Roti", defaults={
            "pieces_per_packet": 25, "price_per_packet": Decimal("100.00"), "price_per_piece": Decimal("4.00"),
            "is_default": True, "display_order": 1,
        })
        kuboos, _ = Product.objects.get_or_create(name="Kuboos", defaults={
            "pieces_per_packet": 5, "price_per_packet": Decimal("30.00"), "display_order": 2,
        })
        Product.objects.get_or_create(name="Burger Buns", defaults={
            "pieces_per_packet": 6, "price_per_packet": Decimal("40.00"), "display_order": 3, "is_active": False,
        })

        shops = [
            ("Lassi Magic", "Route A", "MG Road", "+91 98470 00001"),
            ("Shawarma Hub", "Route A", "Kaloor", "+91 98470 00002"),
            ("Al Reem Restaurant", "Route B", "Edappally", "+91 98470 00003"),
            ("Grill Point", "Route B", "Palarivattom", "+91 98470 00004"),
            ("Arabian Nights Cafe", "Route C", "Kakkanad", "+91 98470 00005"),
        ]
        shop_objs = []
        for name, route, area, phone in shops:
            shop, created = Shop.objects.get_or_create(name=name, area=area, defaults={
                "route": route, "whatsapp_group_name": f"{name} × Bakery",
            })
            if created:
                ShopContact.objects.create(shop=shop, name="Owner", phone=phone)
            shop_objs.append(shop)

        for m in masters:
            if not MasterTarget.objects.filter(master=m, product=rumali).exists():
                MasterTarget.objects.create(master=m, product=rumali, target_pieces=1500,
                                            effective_from=today() - dt.timedelta(days=30), created_by=admin)

        for name, unit in [("Maida", "kg"), ("Oil", "litre"), ("Sugar", "kg"), ("Salt", "kg"), ("Packing covers", "packet")]:
            RawMaterial.objects.get_or_create(name=name, defaults={"unit": unit})
        Vehicle.objects.get_or_create(registration_no="KL-07-AB-1234", defaults={"name": "Ape Auto", "fuel_type": "cng"})
        Vehicle.objects.get_or_create(registration_no="KL-07-CD-5678", defaults={"name": "Activa", "fuel_type": "petrol"})

        for user in masters + boys:
            StaffSalaryProfile.objects.get_or_create(user=user, defaults={
                "full_name": user.display_name,
                "designation": "Master" if user.role == User.Role.MASTER else "Delivery",
                "pay_cycle": StaffSalaryProfile.PayCycle.TEN_DAY,
                "monthly_salary": Decimal("18000") if user.role == User.Role.MASTER else Decimal("15000"),
            })
        StaffSalaryProfile.objects.get_or_create(full_name="Packing Helper", defaults={
            "designation": "Helper", "pay_cycle": StaffSalaryProfile.PayCycle.MONTHLY, "monthly_salary": Decimal("12000"),
        })

        if options["sample_data"]:
            self._sample(admin, masters, boys, rumali, kuboos, shop_objs)

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"  Admin:     admin / {DEMO_PASSWORD}")
        self.stdout.write(f"  Masters:   master1 … master6 / {DEMO_PASSWORD}")
        self.stdout.write(f"  Delivery:  delivery1, delivery2 / {DEMO_PASSWORD}")
        self.stdout.write(self.style.WARNING("  Change these passwords before going live!"))

    def _user(self, username, first, last, role, superuser=False):
        user, created = User.objects.get_or_create(username=username, defaults={
            "first_name": first, "last_name": last, "role": role, "is_staff": superuser, "is_superuser": superuser,
        })
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        return user

    def _sample(self, admin, masters, boys, rumali, kuboos, shops):
        rng = random.Random(42)
        if ProductionLog.objects.exists() or DeliveryLog.objects.exists():
            self.stdout.write("  Sample activity already exists – skipped.")
            return
        for offset in range(6, -1, -1):
            day = today() - dt.timedelta(days=offset)
            for m in masters:
                for shift in ("morning", "afternoon"):
                    log = ProductionLog(master=m, product=rumali, production_date=day, shift=shift,
                                        quantity_pieces=rng.randint(600, 820), proof_note=f"{shift.title()} batch",
                                        created_by=m)
                    log.status = ProductionLog.Status.VERIFIED if offset else ProductionLog.Status.PENDING
                    if offset:
                        log.verified_by, log.verified_at = admin, timezone.now()
                    log.save()
            for shop in shops:
                for hour in (7, 16):
                    log = DeliveryLog.objects.create(
                        shop=shop, product=rumali, delivery_boy=rng.choice(boys), delivery_date=day,
                        packets=rng.randint(4, 14), loose_pieces=rng.choice([0, 0, 5, 10]),
                    )
                    stamp = timezone.make_aware(dt.datetime.combine(day, dt.time(hour, rng.randint(0, 59))))
                    DeliveryLog.objects.filter(pk=log.pk).update(created_at=stamp, updated_at=stamp)
                    DeliveryChange.objects.create(log=log, action="created", changed_by=log.delivery_boy, after=log.snapshot())
                if rng.random() < 0.5:
                    DeliveryLog.objects.create(shop=shop, product=kuboos, delivery_boy=rng.choice(boys),
                                               delivery_date=day, packets=rng.randint(5, 20))
            maida = RawMaterial.objects.get(name="Maida")
            RawMaterialStockEntry.objects.create(material=maida, date=day, quantity=Decimal("150"),
                                                 unit_cost=Decimal("38"), supplier="Local mill", recorded_by=admin)
            ExpenseEntry.objects.create(date=day, category="fuel_cng", amount=Decimal(rng.randint(250, 400)),
                                        vehicle=Vehicle.objects.first(), recorded_by=admin)
        staff = StaffSalaryProfile.objects.first()
        SalaryAdvance.objects.create(staff=staff, amount=Decimal("2000"), note="Festival advance", recorded_by=admin)
        self.stdout.write("  Added 7 days of sample production, deliveries, stock and expenses.")
