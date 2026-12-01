"""Production read-models shared by the Master screen, admin board and reports."""
from dataclasses import dataclass, field

from django.contrib.auth import get_user_model
from django.db.models import Q, Sum

from .models import MasterTarget, ProductionLog

User = get_user_model()


@dataclass
class TargetProgress:
    product: object
    target: int
    produced: int  # pending + verified (rejected entries never count)
    verified: int
    pending: int
    entries: int = 0
    target_obj: object = None

    @property
    def remaining(self):
        return max(self.target - self.produced, 0)

    @property
    def extra(self):
        return max(self.produced - self.target, 0)

    @property
    def percent(self):
        if not self.target:
            return 100 if self.produced else 0
        return min(round(self.produced * 100 / self.target), 999)

    @property
    def bar_percent(self):
        return min(self.percent, 100)


@dataclass
class MasterBoardRow:
    master: object
    progress: list = field(default_factory=list)

    @property
    def total_target(self):
        return sum(p.target for p in self.progress)

    @property
    def total_produced(self):
        return sum(p.produced for p in self.progress)

    @property
    def total_pending(self):
        return sum(p.pending for p in self.progress)

    @property
    def percent(self):
        if not self.total_target:
            return 100 if self.total_produced else 0
        return round(self.total_produced * 100 / self.total_target)


def _sums_by_product(logs):
    rows = logs.values("product").annotate(
        produced=Sum("quantity_pieces", filter=~Q(status=ProductionLog.Status.REJECTED)),
        verified=Sum("quantity_pieces", filter=Q(status=ProductionLog.Status.VERIFIED)),
        pending=Sum("quantity_pieces", filter=Q(status=ProductionLog.Status.PENDING)),
    )
    return {r["product"]: r for r in rows}


def master_progress(master, date):
    """Target vs produced for one master on one date, one row per product."""
    targets = list(MasterTarget.for_master_on(master, date))
    logs = ProductionLog.objects.filter(master=master, production_date=date)
    sums = _sums_by_product(logs)
    rows, seen = [], set()
    for t in targets:
        if t.product_id in seen:
            continue
        seen.add(t.product_id)
        s = sums.get(t.product_id, {})
        rows.append(TargetProgress(t.product, t.target_pieces, s.get("produced") or 0, s.get("verified") or 0,
                                   s.get("pending") or 0, target_obj=t))
    # Products produced without a configured target still show up.
    from catalog.models import Product

    for product in Product.objects.filter(pk__in=[pid for pid in sums if pid not in seen]):
        s = sums[product.pk]
        rows.append(TargetProgress(product, 0, s.get("produced") or 0, s.get("verified") or 0, s.get("pending") or 0))
    return rows


def master_board(date):
    """Progress of every active master for the admin production board."""
    masters = User.objects.filter(role=User.Role.MASTER, is_active=True).order_by("first_name", "username")
    return [MasterBoardRow(master=m, progress=master_progress(m, date)) for m in masters]


def produced_pieces(product, date):
    logs = ProductionLog.objects.filter(product=product, production_date=date)
    return {
        "produced": logs.counted().total_pieces(),
        "verified": logs.verified().total_pieces(),
        "pending": logs.pending().total_pieces(),
        "rejected": logs.filter(status=ProductionLog.Status.REJECTED).total_pieces(),
    }
