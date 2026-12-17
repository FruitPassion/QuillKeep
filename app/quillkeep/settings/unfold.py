"""Configuration of the admin theme (django-unfold)."""

from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext_lazy as _


def _perm(permission, module=None, when=None):
    """Sidebar entry visible only to users holding `permission` (e.g. "pages.view_page"),
    while `module` (see setup.modules) is on and `when(instance settings)` is true.
    """

    def allowed(request):
        if module and not getattr(_instance(request), f"{module}_enabled"):
            return False
        if when and not when(_instance(request)):
            return False
        return request.user.has_perm(permission)

    return allowed


def _item(
    title,
    icon,
    url_name,
    permission,
    active=None,
    module=None,
    when=None,
    namespace="admin:",
):
    item = {
        "title": title,
        "icon": icon,
        "link": reverse_lazy(f"{namespace}{url_name}"),
        "permission": _perm(permission, module, when),
    }
    if active:
        item["active"] = active
    return item


def _pages_active(request):
    """The "Pages" entry (page tree) also covers the list and the forms of pages (same URL prefix)."""
    return request.path.startswith(reverse("admin:pages_page_changelist"))


def _settings_active(request):
    """ "Instance settings" is the list and the form, not the status page below the same prefix."""
    return request.path.startswith(
        reverse("admin:setup_instancesettings_changelist")
    ) and not request.path.startswith(reverse("admin:setup_instancesettings_status"))


def _instance(request):
    # Imported lazily: this module is loaded while the settings are, before the apps are ready.
    from setup.services import get_instance_settings

    return get_instance_settings(request)


def _primary_palette(request):
    """Accent of the admin, derived from the instance colour (a new dict: Unfold writes into it)."""
    return _instance(request).palette


# Neutrals of the admin: the blue-grey of the public site (frontend/styles/base.css). The accent
# (primary) follows the instance colour. Unfold exposes them as --color-base-* / --color-primary-*.
# COLORS must stay a dict, with the callable on one palette only: Unfold merges it with its
# defaults, which hold the text colours ("font"). Replacing the whole dict loses them.
COLORS = {
    "base": {
        "50": "#f7f8fa",
        "100": "#eef1f5",
        "200": "#e2e6ec",
        "300": "#c2cad6",
        "400": "#8d98aa",
        "500": "#687385",
        "600": "#3a4455",
        "700": "#252c39",
        "800": "#1a1f2a",
        "900": "#111318",
        "950": "#0b0c10",
    },
    "primary": _primary_palette,
}


UNFOLD = {
    "SITE_TITLE": lambda request: _instance(request).site_name,
    "SITE_HEADER": lambda request: _instance(request).site_name,
    "SITE_SYMBOL": "auto_stories",
    "SITE_ICON": lambda request: _instance(request).logo_url,
    "SITE_FAVICONS": [
        {
            "rel": "icon",
            "href": lambda request: _instance(request).favicon_url,
        },
    ],
    # "View site" in the user menu (public site) and "View on site" on objects (get_absolute_url).
    "SITE_URL": "/",
    "SHOW_VIEW_ON_SITE": True,
    "COLORS": COLORS,
    "COMMAND": {"search_models": True, "show_history": True},
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        # Same groups and order as before. Left out on purpose: allauth's EmailAddress,
        # SocialApp and SocialToken (they stay reachable by URL).
        "navigation": [
            {
                "title": _("Pages"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Pages"),
                        "account_tree",
                        "pages_page_tree",
                        "pages.change_page",
                        active=_pages_active,
                    ),
                    _item(
                        _("Page templates"),
                        "content_copy",
                        "pages_pagetemplate_changelist",
                        "pages.view_pagetemplate",
                    ),
                    _item(
                        _("Navigation groups"),
                        "menu",
                        "pages_navgroup_changelist",
                        "pages.view_navgroup",
                    ),
                    _item(
                        _("Tags"),
                        "sell",
                        "pages_tag_changelist",
                        "pages.view_tag",
                    ),
                    _item(
                        _("Wanted pages"),
                        "link_off",
                        "health-wanted-pages",
                        "pages.change_page",
                        module="health",
                        namespace="",
                    ),
                    _item(
                        _("Orphan pages"),
                        "explore_off",
                        "health-orphan-pages",
                        "pages.change_page",
                        module="health",
                        namespace="",
                    ),
                    _item(
                        _("Ignored titles"),
                        "visibility_off",
                        "health_ignoredtitle_changelist",
                        "health.view_ignoredtitle",
                        module="health",
                    ),
                    _item(
                        _("Import"),
                        "upload_file",
                        "exchange-import",
                        "pages.add_page",
                        module="exchange",
                        namespace="",
                    ),
                ],
            },
            {
                "title": _("Campaigns"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Campaigns"),
                        "flag",
                        "campaigns_campaign_changelist",
                        "campaigns.view_campaign",
                        module="campaigns",
                    ),
                    _item(
                        _("Sessions"),
                        "casino",
                        "campaigns_session_changelist",
                        "campaigns.view_session",
                        module="campaigns",
                    ),
                ],
            },
            {
                "title": _("Maps"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Maps"),
                        "map",
                        "maps_map_changelist",
                        "maps.view_map",
                        module="maps",
                    ),
                    _item(
                        _("Marker icons"),
                        "location_on",
                        "maps_mapmarkericon_changelist",
                        "maps.view_mapmarkericon",
                        module="maps",
                    ),
                ],
            },
            {
                "title": _("Calendar"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Calendars"),
                        "calendar_month",
                        "timeline_calendar_changelist",
                        "timeline.view_calendar",
                        module="calendar",
                    ),
                    _item(
                        _("Calendar entries"),
                        "event_note",
                        "timeline_calendarentry_changelist",
                        "timeline.view_calendarentry",
                        module="calendar",
                    ),
                    _item(
                        _("Eras"),
                        "hourglass_empty",
                        "timeline_era_changelist",
                        "timeline.view_era",
                        module="calendar",
                    ),
                    _item(
                        _("Seasons"),
                        "wb_sunny",
                        "timeline_season_changelist",
                        "timeline.view_season",
                        module="calendar",
                    ),
                ],
            },
            {
                "title": _("Media"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Markdown images"),
                        "image",
                        "core_markdownimage_changelist",
                        "core.view_markdownimage",
                    ),
                ],
            },
            {
                "title": _("Instance"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Instance settings"),
                        "settings",
                        "setup_instancesettings_changelist",
                        "setup.change_instancesettings",
                        active=_settings_active,
                    ),
                    _item(
                        _("Instance status"),
                        "monitor_heart",
                        "setup_instancesettings_status",
                        "setup.change_instancesettings",
                    ),
                    _item(
                        _("Discord webhooks"),
                        "campaign",
                        "announcements_discordwebhook_changelist",
                        "announcements.view_discordwebhook",
                        module="announcements",
                    ),
                ],
            },
            {
                "title": _("Authentication"),
                "separator": True,
                "collapsible": False,
                "items": [
                    _item(
                        _("Users"), "person", "auth_user_changelist", "auth.view_user"
                    ),
                    _item(
                        _("Groups"), "group", "auth_group_changelist", "auth.view_group"
                    ),
                    _item(
                        _("Allowed Discord users"),
                        "badge",
                        "accounts_alloweddiscorduser_changelist",
                        "accounts.view_alloweddiscorduser",
                    ),
                    _item(
                        _("Invitations"),
                        "mail",
                        "accounts_invitation_changelist",
                        "accounts.view_invitation",
                        when=lambda config: config.registration_mode == "invite",
                    ),
                    _item(
                        _("Social accounts"),
                        "handshake",
                        "socialaccount_socialaccount_changelist",
                        "socialaccount.view_socialaccount",
                    ),
                ],
            },
        ],
    },
}
