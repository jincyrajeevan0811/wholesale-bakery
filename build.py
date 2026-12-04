"""
Vercel build step (see [tool.vercel.scripts] in pyproject.toml).

1. Applies database migrations to the MySQL/TiDB database in DATABASE_URL.
2. Creates/updates the admin login from DJANGO_ADMIN_USERNAME / DJANGO_ADMIN_PASSWORD.
3. Optionally loads demo data when SEED_DEMO_DATA=1.
"""
import os
import subprocess
import sys


def manage(*args):
    print(f"$ python manage.py {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, "manage.py", *args], check=True)


def main():
    if not os.environ.get("DATABASE_URL"):
        print("DATABASE_URL is not set – skipping migrations. Add it in Vercel → Settings → Environment Variables.")
        return
    manage("migrate", "--noinput")
    manage("ensure_admin")
    if os.environ.get("SEED_DEMO_DATA", "").lower() in ("1", "true", "yes"):
        manage("seed_demo", "--sample-data")


if __name__ == "__main__":
    main()
