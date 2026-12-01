from django.conf import settings

from core.utils import today


def app_context(request):
    cfg = settings.BAKERY
    data = {
        "COMPANY_NAME": cfg["COMPANY_NAME"],
        "COMPANY_TAGLINE": cfg["COMPANY_TAGLINE"],
        "TODAY": today(),
        "TIME_ZONE": settings.TIME_ZONE,
        "LAYOUT": "layouts/mobile.html",
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_admin_role:
        data["LAYOUT"] = "layouts/admin.html"
        from production.models import ProductionLog

        data["PENDING_PROOFS"] = ProductionLog.objects.filter(status=ProductionLog.Status.PENDING).count()
    return data
