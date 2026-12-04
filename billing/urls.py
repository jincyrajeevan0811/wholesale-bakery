from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("", views.bill_list, name="list"),
    path("generate/", views.bills_generate, name="generate"),
    path("cron/daily/", views.cron_daily_bills, name="cron_daily"),
    path("<int:pk>/", views.bill_detail, name="detail"),
    path("<int:pk>/resend/", views.bill_resend, name="resend"),
]
