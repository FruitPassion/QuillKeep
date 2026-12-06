from django.conf import settings

from .services import get_instance_settings


def instance(request):
    """``instance``: identity of this wiki. ``PROJECT_NAME`` / ``PROJECT_URL``: the software itself."""
    return {
        "instance": get_instance_settings(request),
        "PROJECT_NAME": settings.PROJECT_NAME,
        "PROJECT_URL": settings.PROJECT_URL,
        "EMAIL_CONFIGURED": settings.EMAIL_CONFIGURED,
        # Set by the preview of the admin (setup.preview): the banner is always in the page.
        "preview_mode": bool(getattr(request, "theme_preview", False)),
    }
