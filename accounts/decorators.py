"""Role-based access control for function-based views."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

ADMIN = "admin"
MASTER = "master"
DELIVERY = "delivery"


def user_has_role(user, roles):
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_admin_role:
        return ADMIN in roles
    return user.role in roles


def role_required(*roles):
    """Allow the view only for users whose role is in `roles` (403 otherwise)."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            if not user_has_role(request.user, roles):
                raise PermissionDenied("You do not have access to this screen.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


admin_required = role_required(ADMIN)
master_required = role_required(MASTER)
delivery_required = role_required(DELIVERY, ADMIN)
