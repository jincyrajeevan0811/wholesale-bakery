from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("products/", views.product_list, name="product_list"),
    path("products/new/", views.product_create, name="product_create"),
    path("products/<int:pk>/edit/", views.product_edit, name="product_edit"),
    path("products/<int:pk>/toggle/", views.product_toggle, name="product_toggle"),
    path("shops/", views.shop_list, name="shop_list"),
    path("shops/new/", views.shop_create, name="shop_create"),
    path("shops/<int:pk>/", views.shop_detail, name="shop_detail"),
    path("shops/<int:pk>/edit/", views.shop_edit, name="shop_edit"),
    path("shops/<int:pk>/toggle/", views.shop_toggle, name="shop_toggle"),
]
