from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("", views.profit_loss, name="pnl"),
    # Staff & salary
    path("staff/", views.staff_list, name="staff_list"),
    path("staff/new/", views.staff_create, name="staff_create"),
    path("staff/<int:pk>/", views.staff_detail, name="staff_detail"),
    path("staff/<int:pk>/edit/", views.staff_edit, name="staff_edit"),
    path("advances/", views.advance_list, name="advance_list"),
    path("advances/new/", views.advance_create, name="advance_create"),
    path("advances/<int:pk>/edit/", views.advance_edit, name="advance_edit"),
    path("salary/", views.salary_list, name="salary_list"),
    path("salary/run/", views.salary_run, name="salary_run"),
    path("salary/staff/<int:staff_pk>/new/", views.salary_create, name="salary_create"),
    path("salary/<int:pk>/", views.salary_payslip, name="salary_payslip"),
    path("salary/<int:pk>/edit/", views.salary_edit, name="salary_edit"),
    path("salary/<int:pk>/paid/", views.salary_mark_paid, name="salary_mark_paid"),
    path("salary/<int:pk>/reopen/", views.salary_reopen, name="salary_reopen"),
    # Raw materials
    path("materials/", views.material_list, name="material_list"),
    path("materials/new/", views.material_create, name="material_create"),
    path("materials/<int:pk>/edit/", views.material_edit, name="material_edit"),
    path("stock/new/", views.stock_entry_create, name="stock_create"),
    path("stock/<int:pk>/edit/", views.stock_entry_edit, name="stock_edit"),
    # Expenses
    path("expenses/", views.expense_list, name="expense_list"),
    path("expenses/new/", views.expense_create, name="expense_create"),
    path("expenses/<int:pk>/edit/", views.expense_edit, name="expense_edit"),
    path("vehicles/new/", views.vehicle_create, name="vehicle_create"),
    path("vehicles/<int:pk>/edit/", views.vehicle_edit, name="vehicle_edit"),
    # Income
    path("income/", views.income_list, name="income_list"),
    path("income/new/", views.income_create, name="income_create"),
    path("income/<int:pk>/edit/", views.income_edit, name="income_edit"),
]
