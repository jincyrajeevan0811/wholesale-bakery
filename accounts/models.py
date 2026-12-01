from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Single user table for every role in the bakery.

    * Admin     – full back-office access
    * Master    – production staff; sees only the Master screen
    * Delivery  – delivery boys; sees only the Delivery screen
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MASTER = "master", "Production Master"
        DELIVERY = "delivery", "Delivery Boy"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MASTER, db_index=True)
    phone = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["first_name", "username"]
        verbose_name = "user"
        verbose_name_plural = "users"

    def save(self, *args, **kwargs):
        # Superusers are always treated as Admins in the app.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def is_master_role(self):
        return self.role == self.Role.MASTER and not self.is_superuser

    @property
    def is_delivery_role(self):
        return self.role == self.Role.DELIVERY and not self.is_superuser

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        name = self.display_name.split()
        letters = "".join(part[0] for part in name[:2]) if name else self.username[:2]
        return letters.upper()

    def __str__(self):
        return self.display_name
