from django.urls import path

from . import views

app_name = "delivery"

urlpatterns = [
    # Delivery boy (mobile)
    path("", views.delivery_home, name="home"),
    path("history/", views.delivery_history, name="history"),
    path("<int:pk>/edit/", views.delivery_edit, name="edit"),
    # Admin
    path("summary/", views.delivery_summary, name="summary"),
    path("new/", views.delivery_create_admin, name="create_admin"),
    path("shop/<int:shop_pk>/<str:date>/", views.shop_day_detail, name="shop_day"),
    path("<int:pk>/void/", views.delivery_void, name="void"),
]
