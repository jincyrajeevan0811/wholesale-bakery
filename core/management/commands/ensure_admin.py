"""
Create or update the admin login from environment variables (safe to run on every deploy).

    DJANGO_ADMIN_USERNAME   default: admin
    DJANGO_ADMIN_PASSWORD   required – the command does nothing without it
    DJANGO_ADMIN_EMAIL      optional
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the admin user from DJANGO_ADMIN_USERNAME / DJANGO_ADMIN_PASSWORD if it doesn't exist."

    def add_arguments(self, parser):
        parser.add_argument("--reset-password", action="store_true",
                            help="Also reset the password of an existing admin to DJANGO_ADMIN_PASSWORD.")

    def handle(self, *args, **options):
        User = get_user_model()
        username = os.environ.get("DJANGO_ADMIN_USERNAME", "admin")
        password = os.environ.get("DJANGO_ADMIN_PASSWORD")
        if not password:
            self.stdout.write("DJANGO_ADMIN_PASSWORD not set – no admin account created.")
            return
        user = User.objects.filter(username=username).first()
        if user is None:
            User.objects.create_superuser(
                username=username, email=os.environ.get("DJANGO_ADMIN_EMAIL", ""), password=password,
                first_name="Admin",
            )
            self.stdout.write(self.style.SUCCESS(f"Admin user '{username}' created."))
        elif options["reset_password"] or os.environ.get("DJANGO_ADMIN_RESET_PASSWORD") == "1":
            user.set_password(password)
            user.is_active = user.is_staff = user.is_superuser = True
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Admin user '{username}' password reset."))
        else:
            self.stdout.write(f"Admin user '{username}' already exists.")
