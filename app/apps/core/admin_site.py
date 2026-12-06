from django.utils.translation import gettext_lazy as _
from unfold.sites import UnfoldAdminSite


class CustomAdminSite(UnfoldAdminSite):
    """Admin site (default site, see MyAdminConfig). The menu is UNFOLD["SIDEBAR"]."""

    index_title = _("Administration")

    # Same name as the rest of the admin (UNFOLD["SITE_TITLE"]): the one of the instance.
    @property
    def site_header(self):
        from setup.services import get_instance_settings

        return get_instance_settings().site_name

    @property
    def site_title(self):
        return self.site_header

    def get_sidebar_list(self, request):
        # A group with no visible entry (module turned off, no permission) would otherwise
        # leave its title alone in the menu.
        return [
            group
            for group in super().get_sidebar_list(request)
            if any(item.get("has_permission", True) for item in group["items"])
        ]
