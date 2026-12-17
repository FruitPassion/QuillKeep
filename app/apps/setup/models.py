from colorfield.fields import ColorField
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.utils.convert import optimize_image

DEFAULT_PRIMARY_COLOR = "#2563EB"


def theme_choices():
    # A callable, so that adding a theme (setup.themes) needs no migration.
    from .themes import THEME_CHOICES

    return THEME_CHOICES


def texture_choices():
    from .ambiance import texture_choices as choices

    return choices()


def shape_choices():
    from .ambiance import shape_choices as choices

    return choices()


def veil_choices():
    from .ambiance import veil_choices as choices

    return choices()


def banner_fit_choices():
    from .ambiance import banner_fit_choices as choices

    return choices()


def banner_position_choices():
    from .ambiance import banner_position_choices as choices

    return choices()


def card_choices():
    from .ambiance import card_choices as choices

    return choices()


def font_choices():
    from .fonts import font_choices as choices

    return choices()


def language_choices():
    # A callable, so that adding a language to settings.LANGUAGES needs no migration.
    return list(settings.LANGUAGES)


class RegistrationMode(models.TextChoices):
    CLOSED = "closed", _("Closed: accounts are created by an administrator")
    INVITE = "invite", _("By invitation: accounts are created from a link you send")
    OPEN = "open", _("Open: anyone can create an account")


class InstanceSettings(models.Model):
    """Identity and look of this instance. A single row (pk=1), edited from the admin.

    The effective values (environment variables first, then this row, then the defaults) are
    resolved by ``setup.services.get_instance_settings``: read them from there, not from
    the row.
    """

    site_name = models.CharField(
        _("Site name"),
        max_length=80,
        blank=True,
        help_text=_("Shown in the header, the page titles and the admin."),
    )
    tagline = models.CharField(
        _("Tagline"),
        max_length=160,
        blank=True,
        help_text=_("Short description of the wiki."),
    )
    meta_description = models.CharField(
        _("Meta description"),
        max_length=300,
        blank=True,
        help_text=_("Description shown by search engines. Defaults to the tagline."),
    )
    logo = models.ImageField(
        _("Logo"),
        upload_to="instance/",
        blank=True,
        help_text=_("Shown in the header and on the login page."),
    )
    favicon = models.ImageField(
        _("Favicon"),
        upload_to="instance/",
        blank=True,
        help_text=_("Defaults to the logo."),
    )
    theme = models.CharField(
        _("Theme"),
        max_length=20,
        choices=theme_choices,
        default="classic",
        help_text=_(
            "The mood of the site: tint of the backgrounds, bars and default colours. "
            "Every colour below can still be changed."
        ),
    )
    primary_color = ColorField(
        _("Accent colour"),
        blank=True,
        default="",
        help_text=_(
            "Links and buttons. The other shades are derived from it. "
            "Empty: the colour of the theme."
        ),
    )
    secondary_color = ColorField(
        _("Secondary colour"),
        blank=True,
        default="",
        help_text=_(
            "Hovered links, quotes, rules. Empty: the secondary colour of the theme."
        ),
    )
    header_color = ColorField(
        _("Header colour"),
        blank=True,
        default="",
        help_text=_("The bar at the top of the pages. Empty: the theme's."),
    )
    heading_font = models.CharField(
        _("Title font"),
        max_length=20,
        blank=True,
        choices=font_choices,
        help_text=_("Font of the titles. By default, the theme's."),
    )
    body_font = models.CharField(
        _("Text font"),
        max_length=20,
        blank=True,
        choices=font_choices,
        help_text=_("Font of the text. By default, the theme's."),
    )
    texture = models.CharField(
        _("Background texture"),
        max_length=12,
        blank=True,
        choices=texture_choices,
        help_text=_("A light pattern on the background of the pages."),
    )
    corner_style = models.CharField(
        _("Corners"),
        max_length=8,
        blank=True,
        choices=shape_choices,
        help_text=_("Shape of buttons, cards and boxes."),
    )
    card_style = models.CharField(
        _("Cards"),
        max_length=10,
        blank=True,
        choices=card_choices,
        help_text=_("How cards and lists stand out from the page."),
    )
    background_image = models.ImageField(
        _("Background image"),
        upload_to="instance/",
        blank=True,
        help_text=_("Replaces the texture. A veil keeps the text readable."),
    )
    background_veil = models.CharField(
        _("Veil over the background image"),
        max_length=8,
        choices=veil_choices,
        default="medium",
        help_text=_(
            "The stronger the veil, the easier the text is to read and the less the image shows."
        ),
    )
    show_banner = models.BooleanField(
        _("Banner on the home page"),
        default=False,
        help_text=_(
            "A wide band with the name and tagline of the wiki, above the home page."
        ),
    )
    banner_image = models.ImageField(
        _("Banner image"),
        upload_to="instance/",
        blank=True,
        help_text=_(
            "Behind the banner. Without it, a gradient of the theme's colours."
        ),
    )
    banner_fit = models.CharField(
        _("Banner image fit"),
        max_length=8,
        choices=banner_fit_choices,
        default="cover",
        help_text=_(
            "How the image fills the banner. Fill crops it; the whole image leaves the "
            "banner colour around it."
        ),
    )
    banner_position = models.CharField(
        _("Banner image position"),
        max_length=8,
        choices=banner_position_choices,
        default="center",
        help_text=_("The part of the image that stays in view when it is cropped."),
    )
    show_recent_pages = models.BooleanField(
        _("Recent pages on the home page"),
        default=False,
        help_text=_(
            "The latest new pages and the latest rewritten ones, below the text of the home "
            "page. Each reader sees those they may read."
        ),
    )
    type_colors = models.JSONField(
        _("Colours by page type"),
        default=dict,
        blank=True,
        help_text=_("Colour of each type of page; empty: automatic."),
    )
    footer_color = ColorField(
        _("Footer colour"),
        blank=True,
        default="",
        help_text=_("The bar at the bottom of the pages. Empty: the theme's."),
    )
    footer_text = models.CharField(
        _("Footer text"),
        max_length=200,
        blank=True,
        help_text=_("Shown in the footer of the public site."),
    )
    registration_mode = models.CharField(
        _("Registration"),
        max_length=10,
        choices=RegistrationMode.choices,
        default=RegistrationMode.CLOSED,
        help_text=_(
            "Closed: only accounts created by an administrator (and Discord accounts "
            "listed in the allowed Discord users) can sign in. By invitation: people "
            "sign up from a link created in the Invitations."
        ),
    )
    public_read = models.BooleanField(
        _("Public wiki"),
        default=True,
        help_text=_(
            "When off, visitors must sign in to read anything. Uploaded images are still "
            "served by the web server and stay reachable to anyone who knows their address."
        ),
    )
    discord_client_id = models.CharField(
        _("Discord client ID"), max_length=100, blank=True
    )
    discord_secret = models.CharField(
        _("Discord client secret"), max_length=200, blank=True
    )
    default_language = models.CharField(
        _("Site language"),
        max_length=10,
        choices=language_choices,
        help_text=_(
            "Language of the whole site. With the Multilingual module on, it is the main "
            "language of the content, shown to visitors whose browser asks for none of the "
            "available ones."
        ),
    )
    campaigns_enabled = models.BooleanField(
        _("Campaigns"),
        default=True,
        help_text=_(
            "Campaigns and their sessions. When off they are hidden everywhere; nothing is deleted."
        ),
    )
    calendar_enabled = models.BooleanField(
        _("Calendar"),
        default=True,
        help_text=_(
            "The world calendar. When off it is hidden everywhere; nothing is deleted."
        ),
    )
    maps_enabled = models.BooleanField(
        _("Maps"),
        default=True,
        help_text=_(
            "Interactive maps and their markers. When off they are hidden everywhere; nothing is deleted."
        ),
    )
    health_enabled = models.BooleanField(
        _("Wiki health"),
        default=True,
        help_text=_(
            "Reports on the state of the wiki, such as the pages that are linked to but not "
            "written yet. When off they leave the administration."
        ),
    )
    network_enabled = models.BooleanField(
        _("Connection graph"),
        default=True,
        help_text=_(
            "A graph of how pages connect, around each page and for the whole wiki. When off "
            "it is hidden everywhere."
        ),
    )
    exchange_enabled = models.BooleanField(
        _("Import and export"),
        default=True,
        help_text=_(
            "Bring in a world written elsewhere, such as an Obsidian vault. When off it is "
            "hidden everywhere."
        ),
    )
    multilingual_enabled = models.BooleanField(
        _("Multilingual"),
        default=False,
        help_text=_(
            "Pages, tags, campaigns, maps and the calendar can be written in several "
            "languages, and visitors choose theirs. When off, the site has a single "
            "language; translations are kept."
        ),
    )
    announcements_enabled = models.BooleanField(
        _("Discord announcements"),
        default=False,
        help_text=_(
            "Announce new and changed pages and sessions in a Discord channel, through "
            "webhooks. Off by default: it sends text out of the site. When off, nothing is "
            "sent; the webhooks are kept."
        ),
    )
    auto_backup = models.BooleanField(
        _("Automatic backup"),
        default=False,
        help_text=_(
            "Once a day, a copy of the database and of the uploaded files is kept on the server "
            "(the latest few). It is on the same disk as the site: download copies from time to "
            "time, or copy them elsewhere."
        ),
    )
    setup_completed_at = models.DateTimeField(
        _("Setup completed at"), null=True, blank=True, editable=False
    )

    class Meta:
        verbose_name = _("Instance settings")
        verbose_name_plural = _("Instance settings")
        # A backup holds everything (accounts, GM notes, secret key): not for whoever may only
        # change the settings.
        permissions = [("download_backup", _("Can download a backup"))]

    def __str__(self):
        return str(self.site_name or _("Instance settings"))

    def save(self, *args, **kwargs):
        self.pk = 1  # singleton
        # Wide images are shrunk and stored as WebP: a banner is not worth a 6 MB photo.
        optimize_image(self.banner_image, max_width=2000)
        optimize_image(self.background_image, max_width=2000)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass  # singleton: it can be emptied, not removed

    @classmethod
    def load(cls) -> "InstanceSettings":
        return cls.objects.get_or_create(pk=1)[0]


class CustomFont(models.Model):
    """A font uploaded by the administrator, offered next to the fonts of the instance."""

    name = models.CharField(_("Name"), max_length=40)
    file = models.FileField(_("Font file"), upload_to="fonts/")
    created_at = models.DateTimeField(_("Added on"), auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        verbose_name = _("Custom font")
        verbose_name_plural = _("Custom fonts")

    def __str__(self):
        return self.name
