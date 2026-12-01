from django.urls import path

from . import views

app_name = "production"

urlpatterns = [
    # Master (mobile)
    path("master/", views.master_home, name="master_home"),
    path("master/history/", views.master_history, name="master_history"),
    path("master/entries/<int:pk>/edit/", views.master_log_edit, name="master_log_edit"),
    # Admin
    path("logs/", views.log_list, name="log_list"),
    path("logs/new/", views.log_create, name="log_create"),
    path("logs/verify/", views.log_bulk_verify, name="log_bulk_verify"),
    path("logs/<int:pk>/", views.log_detail, name="log_detail"),
    path("logs/<int:pk>/edit/", views.log_edit, name="log_edit"),
    path("logs/<int:pk>/review/", views.log_review, name="log_review"),
    path("logs/<int:pk>/proof/", views.proof_file, name="proof"),
    path("targets/", views.target_list, name="target_list"),
    path("targets/new/", views.target_create, name="target_create"),
    path("targets/<int:pk>/edit/", views.target_edit, name="target_edit"),
]
