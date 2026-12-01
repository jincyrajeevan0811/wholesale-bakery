from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import admin_required
from .forms import LoginForm, StaffUserCreationForm, StaffUserUpdateForm
from .models import User


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@admin_required
def user_list(request):
    users = User.objects.all().order_by("role", "first_name", "username")
    role = request.GET.get("role", "")
    q = request.GET.get("q", "").strip()
    if role:
        users = users.filter(role=role)
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q)
        )
    page = Paginator(users, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "accounts/user_list.html",
        {"page_obj": page, "roles": User.Role.choices, "role": role, "q": q},
    )


@admin_required
def user_create(request):
    form = StaffUserCreationForm(request.POST or None, initial={"role": request.GET.get("role", User.Role.MASTER)})
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"User “{user}” created as {user.get_role_display()}.")
        return redirect("accounts:user_list")
    return render(
        request,
        "partials/form_page.html",
        {"form": form, "title": "Add user", "subtitle": "Create a login for an admin, master or delivery boy.",
         "back_url": "accounts:user_list", "submit_label": "Create user"},
    )


@admin_required
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = StaffUserUpdateForm(request.POST or None, instance=user)
    if request.method == "POST" and form.is_valid():
        if user == request.user and not form.cleaned_data.get("is_active"):
            form.add_error("is_active", "You cannot deactivate your own account.")
        else:
            form.save()
            messages.success(request, f"User “{user}” updated.")
            return redirect("accounts:user_list")
    return render(
        request,
        "partials/form_page.html",
        {"form": form, "title": f"Edit user · {user}", "back_url": "accounts:user_list", "submit_label": "Save changes"},
    )
