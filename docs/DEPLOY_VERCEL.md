# Deploy for free: Vercel + TiDB Cloud (MySQL)

The project is ready for Vercel's Hobby (free) plan:

* **App:** Vercel detects Django from `manage.py`, runs `bakery/wsgi.py` as a function and serves
  `/static/` from its CDN.
* **Database:** [TiDB Cloud Starter](https://tidbcloud.com) is a free, MySQL-compatible database.
  Aiven's free MySQL plan was retired in November 2026. Any MySQL 8 server also works if you have one.
* **Build:** `build.py` runs on every deploy. It applies migrations and creates the admin login.
* **Proof photos:** these are stored in the database, because Vercel has no permanent disk. Photos
  are shrunk to about 300 KB before they're saved.
* **1:00 AM billing:** a Vercel Cron job (`vercel.json`) calls `/billing/cron/daily/`.

---

## 1. Create the free database (TiDB Cloud Starter)

1. Sign up at https://tidbcloud.com (Google/GitHub login works; no card needed for Starter).
2. **Create cluster → Starter**. Pick the region closest to your users (e.g. *Singapore / ap-southeast-1*
   for India).
3. Open the cluster → **Connect**:
   * Connect with: **General**.
   * Click **Generate password** and copy it now, because it's shown only once.
4. Open **SQL Editor** (or Chat2Query) and create the database:
   ```sql
   CREATE DATABASE bakery;
   ```
5. Build your connection URL from the values in the Connect dialog:
   ```
   mysql://USER:PASSWORD@HOST:4000/bakery
   ```
   Example:
   `mysql://3xYzAbC.root:MyPass123@gateway01.ap-southeast-1.prod.aws.tidbcloud.com:4000/bakery`

   If the password contains special characters, URL-encode them: `@` → `%40`, `:` → `%3A`,
   `/` → `%2F`, `#` → `%23`, `?` → `%3F`.

SSL is switched on automatically for `tidbcloud.com` hosts. You don't need to download a
certificate.

## 2. Import the repository into Vercel

On the **New Project** screen, use these settings:

| Setting | Value |
|---|---|
| Application Preset | **Django** |
| Root Directory | `./` |
| Build and Output Settings | leave as default (do **not** override the Build Command) |

Add these **Environment Variables** before clicking Deploy:

| Key | Value |
|---|---|
| `DATABASE_URL` | your URL from step 1 |
| `DJANGO_SECRET_KEY` | a long random string, e.g. from https://djecrety.ir |
| `DJANGO_ADMIN_USERNAME` | `admin` (or your choice) |
| `DJANGO_ADMIN_PASSWORD` | a strong password for your admin login |
| `CRON_SECRET` | another long random string (protects the billing URL) |
| `BAKERY_COMPANY_NAME` | e.g. `Faez Rumali` (optional) |
| `SEED_DEMO_DATA` | `1` only to try it with demo data, then remove it (see note) |

Click **Deploy**. The build log should show:

```
$ python manage.py migrate --noinput
  Applying accounts.0001_initial... OK
  ...
$ python manage.py ensure_admin
Admin user 'admin' created.
```

Open the `https://<project>.vercel.app` URL and sign in with your admin username and password.

> **About `SEED_DEMO_DATA=1`:** this creates demo users (`master1`, `delivery1`, …) with the
> publicly known password `bakery@123`. Use it only to try the app. Then delete those users under
> *Users & roles* (or deactivate them) and remove the variable.

## 3. After the first deploy

* **Add your real staff.** Sign in as admin, open **Users & roles**, and add your masters and
  delivery boys with their own passwords.
* **Custom domain:** in Vercel go to **Settings → Domains**. Add the domain to
  `DJANGO_ALLOWED_HOSTS` (comma-separated), then redeploy.
* **Changing environment variables:** Vercel only applies them on the next deployment. Use
  **Deployments → … → Redeploy**.
* **Forgot the admin password:** set `DJANGO_ADMIN_RESET_PASSWORD=1` with a new
  `DJANGO_ADMIN_PASSWORD` and redeploy. Remove the reset flag afterwards.

## 4. Nightly billing on Vercel

`vercel.json` schedules `/billing/cron/daily/` at `30 19 * * *` UTC, which is 1:00 AM IST.

* On the free Hobby plan, Vercel runs a daily cron job at some point **within the scheduled hour**.
  The bill can go out anywhere between about 12:30 and 1:30 AM IST. That's always after midnight,
  so it always bills the day that just ended.
* Vercel sends `Authorization: Bearer <CRON_SECRET>`; any other caller gets `403`.
* To send bills on WhatsApp for real, set `BILL_DISPATCH_BACKEND` to `webhook` or
  `whatsapp_cloud`, plus that backend's variables (see `.env.example`). Until then, bills are
  generated and logged, and admins can share them from the **Shop bills** page with WhatsApp links.
* You can always run billing by hand from **Shop bills → Generate & send**.

## 5. Limits to know about (free plans)

| Item | Limit |
|---|---|
| Vercel request size | 4.5 MB. Photos are shrunk in the browser first, so normal phone photos are fine. |
| Function time | `maxDuration` is 60 s in `vercel.json`, which is plenty for pages and billing. |
| Cold starts | The first request after a quiet period can take 1–3 s. |
| TiDB Cloud Starter | A generous free monthly quota (storage + request units), more than a small bakery needs. Check the current figures on TiDB's pricing page. |
| Hobby plan | For personal, non-commercial use under Vercel's terms. A business would normally use Vercel Pro. |

## Troubleshooting

| Symptom | Fix |
|---|---|
| Build log says `DATABASE_URL is not set – skipping migrations` | Add `DATABASE_URL`, then redeploy. |
| `Access denied for user` | Wrong user or password, or the password isn't URL-encoded. Generate a new password in TiDB → Connect. |
| `Unknown database 'bakery'` | Run `CREATE DATABASE bakery;` in TiDB's SQL editor. |
| `Bad Request (400)` on a custom domain | Add the domain to `DJANGO_ALLOWED_HOSTS` and redeploy. |
| `CSRF verification failed` on a custom domain | Add `https://your-domain` to `DJANGO_CSRF_TRUSTED_ORIGINS` and redeploy. |
| Page shows *Server Error (500)* | Vercel → **Logs** shows the Python traceback. To see the error page itself, temporarily set `DJANGO_DEBUG=True` and redeploy; turn it off afterwards. |

## Running locally against the same database

```bash
cp .env.example .env              # put the same DATABASE_URL in .env
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

`MEDIA_STORAGE=database` in `.env` makes local uploads go to the database too, so photos uploaded
locally also show up on the live site.
