from django.urls import path

from . import views

app_name = "stock"

urlpatterns = [
    path("reconcile/", views.reconcile, name="reconcile"),
    path("history/", views.reconciliation_list, name="list"),
]
