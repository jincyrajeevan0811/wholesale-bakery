# Wholesale Bakery – Production, Delivery, Billing & Finance

A monolithic **Python Django** web application for a wholesale flatbread company supplying
**Rumali Roti** and **Kuboos** (and future products such as Burger Buns).

It uses only standard Django: function-based views, `ModelForm`s, the ORM and
server-rendered, mobile-friendly HTML templates. There is no REST API and no front-end framework.

| Area | What it does |
|---|---|
| **Products & packaging** | Pieces per packet (default 25), packet and loose-piece rates, active/inactive, default product |
| **Masters (production)** | Daily targets per master, a mobile entry screen with photo/note proof, and admin verification (Pending / Verified / Rejected) |
| **Shops** | Routes and areas, several phone numbers, WhatsApp group name/link/ID, auto-billing switch |
| **Delivery boys** | Mobile entry of packets + loose pieces with a live total; several drops per shop per day |
| **CCTV drill-down** | Per-shop daily total; opening a shop shows every drop with its exact created/updated time and full edit history |
| **Nightly closing** | Opening + produced − delivered = expected, compared with the physical count to show the shortage |
| **1:00 AM billing** | Bills each shop for the day and sends them to its WhatsApp group / numbers, with a dispatch log |
| **Salaries** | 10-day cycles (with the 11-day cycle in 31-day months) or monthly pay, advances with notes, payslips |
| **Raw materials** | Inward log for maida, oil, sugar, salt, etc., with cost |
| **Vehicle & expenses** | Petrol, CNG, servicing and repairs per vehicle, plus other running costs |
| **Profit & loss** | Sales vs income vs expenses vs salaries, net profit/loss and charts |

---

## Quick start

```bash
git clone https://github.com/jincyrajeevan0811/wholesale-bakery.git
cd wholesale-bakery
./scripts/setup.sh                 # venv, deps, migrations, demo data
source .venv/bin/activate
python manage.py runserver
```

Or step by step:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py makemigrations accounts catalog production delivery stock billing finance
python manage.py migrate
python manage.py seed_demo --sample-data     # optional demo data
python manage.py runserver
```

Then open http://127.0.0.1:8000.

**Demo logins** (created by `seed_demo`, password `bakery@123`). Change these before going live.

| Role | Username | Lands on |
|---|---|---|
| Admin | `admin` | Dashboard (full back office) |
| Master | `master1` … `master6` | Master screen: target, progress, production entry with proof |
| Delivery boy | `delivery1`, `delivery2` | Delivery screen: shop, packets + loose pieces |

Run the tests with `python manage.py test`.

> Migrations are not committed. Run `makemigrations` once, as shown above, to create them for your
> database, and commit them if you deploy from this repository.

---

## Project layout

```
bakery/        settings, root URLs
accounts/      custom User with roles (admin / master / delivery) + role_required decorators
catalog/       Product, Shop, ShopContact
production/    MasterTarget, ProductionLog (proof + verification), master screen, admin board
delivery/      DeliveryLog (timestamps + rate snapshot), DeliveryChange (audit trail)
stock/         DailyReconciliation (nightly closing & shortage)
billing/       ShopBill, ShopBillLine, BillDispatch, dispatch backends, send_daily_bills command
finance/       StaffSalaryProfile, SalaryAdvance, SalaryRecord, RawMaterial, RawMaterialStockEntry,
               Vehicle, ExpenseEntry, IncomeEntry, P&L services
core/          dashboard, template tags (₹ Indian formatting), seed_demo, tests
templates/     server-rendered HTML (admin layout + mobile layout)
static/        CSS design system, icons, small JS helpers
deploy/        cron and systemd timer for the 1:00 AM billing
```

---

## Key business rules

### Packets ↔ pieces
Everything is stored in **pieces**. Packets are converted with the product's `pieces_per_packet`:

```
10 packets × 25 + 10 loose = 260 pieces
```

Each delivery keeps a **snapshot** of packet size and rates, so changing a price never rewrites past
deliveries or bills.

### Production & proof
* A master logs pieces produced, plus a photo of the stack or slip and/or a batch note. At least one
  is required.
* The admin verifies or rejects each entry, one at a time or in bulk. **Rejected entries never count.**
* Targets are **dated versions** (`effective_from` / `effective_to`). Each log also stores
  `target_pieces_snapshot`, so incentives or target-based pay can be added later without
  recalculating history.
* Proof photos are served only through a login-protected view (the owner master or an admin), never
  as public media.

### Nightly reconciliation

```
Expected remaining = Opening + Total produced − Total delivered
Actual remaining   = Remaining packets × pieces_per_packet + Remaining loose pieces
Shortage           = Expected remaining − Actual remaining − Damaged (optional)
```

* Opening stock is carried over from the previous closing and can be edited.
* Total produced counts pending + verified entries; rejected entries are excluded.
* A positive result is a **shortage**, a negative one a **surplus**. The value uses the piece rate.

### Deliveries & disputes
* A shop can receive any number of drops in a day, and each drop is saved with a timezone-aware
  `created_at` / `updated_at`.
* *Deliveries → shop → Times* shows each drop to the second, who entered it, and every edit or void
  with before/after values, ready to compare with the shop's CCTV.
* Wrong entries are **voided with a reason**, not deleted, so the evidence stays.

### 1:00 AM automatic billing
`python manage.py send_daily_bills` bills **yesterday** by default:

1. It adds up each shop's valid deliveries per product.
2. It creates or refreshes the `ShopBill`, with a WhatsApp-ready message that lists each drop time.
3. It sends the bill to the shop's WhatsApp group ID and/or billing phone numbers, and records every
   attempt in `BillDispatch`.

Options: `--date YYYY-MM-DD`, `--dry-run`, `--resend`.

Schedule it with cron (`deploy/crontab.example`) or the systemd timer in `deploy/`:

```
CRON_TZ=Asia/Kolkata
0 1 * * * cd /srv/wholesale-bakery && .venv/bin/python manage.py send_daily_bills
```

Choose how bills are sent with `BILL_DISPATCH_BACKEND`:

| Backend | Behaviour |
|---|---|
| `console` (default) | Only writes the message to the log; the bill is marked "Logged (no gateway)". |
| `webhook` | Sends JSON `{type, to, message, bill_no, shop, date, amount}` to `BILL_WEBHOOK_URL`. Use this with any WhatsApp gateway, including ones that can post into **groups**. |
| `whatsapp_cloud` | Meta WhatsApp Cloud API. It can send to **phone numbers only**; group sends are skipped. Meta's rules for business-initiated messages (approved templates outside the 24-hour window) still apply. |

Admins can also generate or send bills from the **Shop bills** screen, print a bill, or share it by
hand with `wa.me` links.

### Salaries
* **10-day cycle:** 1–10, 11–20 and 21 to month end. In a 31-day month the last cycle is **11 days**.
  To leave the 31st unpaid, untick *Pay 31st day* on the staff profile.
* **Monthly:** pays the full monthly salary.
* Pay = daily rate × payable days if a daily rate is set. Otherwise the monthly salary is divided by
  the days in the month. Unpaid leave days are deducted.
* **Advances** need an amount, date and note. Outstanding = total advances − amounts already
  deducted. A salary run suggests deducting the outstanding amount, and you can change it.
* `net = base + bonus − other deductions − advance deduction`. Draft records recalculate on save;
  paid records are frozen until reopened.

### Profit & loss

```
Total income   = Sales (delivery value) + Other income
Total expenses = Raw material purchases + Vehicle/fuel + Other operational
Salary outflow = Net pay (paid + unpaid drafts) + Advances recovered in those payslips
Net            = Total income − Total expenses − Salary outflow
```

Salary periods are counted in the month their period **ends**. Cash advances are shown separately so
they aren't counted twice.

---

## Production deployment checklist

* Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and
  `DJANGO_CSRF_TRUSTED_ORIGINS`.
* Use PostgreSQL by setting `POSTGRES_*`.
* Run `python manage.py collectstatic` and serve `staticfiles/` through your web server.
* Run with `gunicorn bakery.wsgi` behind nginx and HTTPS.
* Keep `MEDIA_ROOT` private and back it up; proof photos are streamed through Django.
* Install the 1:00 AM cron job or systemd timer and set a real `BILL_DISPATCH_BACKEND`.
