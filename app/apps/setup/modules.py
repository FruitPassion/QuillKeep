"""Optional parts of the wiki that an instance may turn off (Instance settings, or ENABLE_*).

Turning a module off hides it: its pages answer 404 and it leaves the admin. Its apps stay
installed and its data untouched, so turning it back on restores everything.
"""

from functools import wraps

from django.db.models import Q
from django.http import Http404

from .models import RegistrationMode
from .services import get_instance_settings

ANNOUNCEMENTS = "announcements"
CAMPAIGNS = "campaigns"
CALENDAR = "calendar"
EXCHANGE = "exchange"
HEALTH = "health"
MAPS = "maps"
MULTILINGUAL = "multilingual"
NETWORK = "network"

# Django app owned by each module: its models, permissions and admin log entries.
APPS = {
    ANNOUNCEMENTS: "announcements",
    CAMPAIGNS: "campaigns",
    CALENDAR: "timeline",
    EXCHANGE: "exchange",
    HEALTH: "health",
    MAPS: "maps",
    MULTILINGUAL: "multilingual",
    NETWORK: "network",
}


# First path segment of the public pages of each module (after the language prefix).
URL_SEGMENTS = {
    CAMPAIGNS: "campaigns",
    CALENDAR: "calendar",
    MAPS: "maps",
    NETWORK: "graph",
}


def is_enabled(module: str, request=None) -> bool:
    return getattr(get_instance_settings(request), f"{module}_enabled")


def invitations_enabled(request=None) -> bool:
    """Invitations only exist in the "by invitation" registration mode."""
    return get_instance_settings(request).registration_mode == RegistrationMode.INVITE


def hidden_permissions(request=None, prefix: str = "content_type__") -> Q:
    """Matches the permissions (``prefix``: path to the content type) that the admin hides:
    those of a module that is off, and of the invitations outside their registration mode.
    """
    hidden = Q(pk__in=[])  # matches nothing
    apps = hidden_apps(request)
    if apps:
        hidden |= Q(**{f"{prefix}app_label__in": apps})
    if not invitations_enabled(request):
        hidden |= Q(
            **{f"{prefix}app_label": "accounts", f"{prefix}model": "invitation"}
        )
    return hidden


def hidden_apps(request=None) -> list[str]:
    """Labels of the apps whose module is off."""
    return [app for module, app in APPS.items() if not is_enabled(module, request)]


def hidden_url_pattern(request=None) -> str | None:
    """Regular expression matching the addresses of the modules that are off (or None): their
    public pages and their admin pages.

    For addresses stored as text, such as the link of a notification: "/fr/campaigns/road/",
    "/admin/maps/map/3/change/".
    """
    segments = [
        segment
        for module, segment in URL_SEGMENTS.items()
        if not is_enabled(module, request)
    ]
    if not segments:
        return None
    apps = "|".join(hidden_apps(request))
    public = rf"^/([a-z]{{2,3}}(-[a-z]+)?/)?({'|'.join(segments)})(/|$)"
    return rf"({public})|(^/admin/({apps})/)"


def module_required(module: str):
    """View decorator: the page does not exist while the module is off."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not is_enabled(module, request):
                raise Http404
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


class ModuleAdminMixin:
    """Refuses every admin permission while ``module`` is off: the model leaves the admin.

    Put it first in the bases of the ``ModelAdmin`` and set ``module``.
    """

    module: str

    def has_module_permission(self, request):
        return is_enabled(self.module, request) and super().has_module_permission(
            request
        )

    def has_view_permission(self, request, obj=None):
        return is_enabled(self.module, request) and super().has_view_permission(
            request, obj
        )

    def has_add_permission(self, request, *args):
        # InlineModelAdmin passes the parent object, ModelAdmin does not.
        return is_enabled(self.module, request) and super().has_add_permission(
            request, *args
        )

    def has_change_permission(self, request, obj=None):
        return is_enabled(self.module, request) and super().has_change_permission(
            request, obj
        )

    def has_delete_permission(self, request, obj=None):
        return is_enabled(self.module, request) and super().has_delete_permission(
            request, obj
        )
