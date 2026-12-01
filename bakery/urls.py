from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Bakery Back-Office (Django Admin)"
admin.site.site_title = "Bakery Admin"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("catalog/", include("catalog.urls")),
    path("production/", include("production.urls")),
    path("delivery/", include("delivery.urls")),
    path("stock/", include("stock.urls")),
    path("billing/", include("billing.urls")),
    path("finance/", include("finance.urls")),
    path("", include("core.urls")),
]
