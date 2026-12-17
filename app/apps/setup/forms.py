from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import BaseUserCreationForm
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _

from .models import DEFAULT_PRIMARY_COLOR, RegistrationMode
from .palette import normalize_hex
from .services import token_is_valid
from .themes import DEFAULT_THEME, THEME_CHOICES, THEMES
from .widgets import ThemePicker

# CSS classes of the form controls, defined in frontend/styles/auth.css (not Tailwind utilities:
# Tailwind does not scan Python files).
INPUT_CLASS = "field-control"
FILE_CLASS = "field-file"
COLOR_CLASS = "field-color"


def _style(form: forms.Form) -> None:
    """Gives every widget the same look."""
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect)):
            continue
        if isinstance(widget, forms.ClearableFileInput):
            widget.attrs.setdefault("class", FILE_CLASS)
        elif isinstance(widget, forms.TextInput) and widget.input_type == "color":
            widget.attrs.setdefault("class", COLOR_CLASS)
        else:
            widget.attrs.setdefault("class", INPUT_CLASS)


class WelcomeForm(forms.Form):
    token = forms.CharField(
        label=_("Setup token"),
        widget=forms.TextInput(
            attrs={
                "autocomplete": "off",
                "autocapitalize": "off",
                "spellcheck": "false",
                "autofocus": True,
                "class": f"{INPUT_CLASS} font-mono",
            }
        ),
    )
    # No initial value here: the view proposes the language of the browser or of the server.
    language = forms.ChoiceField(label=_("Language"), choices=settings.LANGUAGES)

    def __init__(self, *args, locked=None, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)
        if locked and "default_language" in locked:
            # LANGUAGE_CODE fixes the language: the choice would be ignored.
            _lock(self, ["language"], {"language": locked["default_language"]})

    def clean_token(self):
        token = self.cleaned_data["token"]
        if not token_is_valid(token):
            raise forms.ValidationError(_("This is not the setup token."))
        return token


def _lock(form: forms.Form, names, locked: dict) -> None:
    """Fields fixed by an environment variable: show the value, do not accept another one."""
    for name in names:
        if name in locked:
            form.fields[name].disabled = True
            form.fields[name].help_text = _(
                "Set by the environment variable %(var)s."
            ) % {"var": locked[name]}


class ConfigureForm(BaseUserCreationForm):
    """Step 2: administrator account, identity, access and modules, in one page.

    Everything is created when it is submitted: no password is ever kept in the session.
    """

    email = forms.EmailField(label=_("Email"), required=True)
    site_name = forms.CharField(
        label=_("Name of your wiki"),
        max_length=80,
        initial=settings.PROJECT_NAME,
        widget=forms.TextInput(attrs={"autofocus": True}),
    )
    tagline = forms.CharField(
        label=_("Tagline"),
        max_length=160,
        required=False,
        help_text=_("Optional. A short description of the wiki."),
    )
    theme = forms.ChoiceField(
        label=_("Theme"),
        choices=THEME_CHOICES,
        initial=DEFAULT_THEME,
        widget=ThemePicker,
        help_text=_(
            "The mood of the site. You can change it, and every colour, later."
        ),
    )
    primary_color = forms.CharField(
        label=_("Accent colour"),
        initial=DEFAULT_PRIMARY_COLOR.lower(),
        widget=forms.TextInput(attrs={"type": "color"}),
    )  # empty in the database when it is the colour of the theme
    logo = forms.ImageField(label=_("Logo"), required=False)
    public_read = forms.BooleanField(
        label=_("Public wiki"),
        required=False,
        initial=True,
        help_text=_("Anyone can read it. Otherwise, visitors must sign in first."),
    )
    registration_mode = forms.ChoiceField(
        label=_("Registration"),
        choices=RegistrationMode.choices,
        initial=RegistrationMode.CLOSED,
    )
    campaigns_enabled = forms.BooleanField(
        label=_("Campaigns"),
        required=False,
        initial=True,
        help_text=_("Campaigns and their sessions."),
    )
    calendar_enabled = forms.BooleanField(
        label=_("Calendar"),
        required=False,
        initial=True,
        help_text=_("A calendar for your world, with its own months and eras."),
    )
    maps_enabled = forms.BooleanField(
        label=_("Maps"),
        required=False,
        initial=True,
        help_text=_("Interactive maps made from your own images, with markers."),
    )
    health_enabled = forms.BooleanField(
        label=_("Wiki health"),
        required=False,
        initial=True,
        help_text=_("Lists the pages that are linked to but not written yet."),
    )

    network_enabled = forms.BooleanField(
        label=_("Connection graph"),
        required=False,
        initial=True,
        help_text=_("Shows how pages connect through their links and relations."),
    )

    exchange_enabled = forms.BooleanField(
        label=_("Import and export"),
        required=False,
        initial=True,
        help_text=_(
            "Bring in a world written in Obsidian or in a folder of Markdown files."
        ),
    )

    multilingual_enabled = forms.BooleanField(
        label=_("Multilingual"),
        required=False,
        initial=False,
        help_text=_("Write the content in several languages. Can be turned on later."),
    )

    announcements_enabled = forms.BooleanField(
        label=_("Discord announcements"),
        required=False,
        initial=False,
        help_text=_(
            "Announce new pages and sessions in a Discord channel. Can be turned on later."
        ),
    )

    class Meta(BaseUserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")

    field_order = (
        "username",
        "email",
        "password1",
        "password2",
        "site_name",
        "tagline",
        "theme",
        "primary_color",
        "logo",
        "public_read",
        "registration_mode",
        "campaigns_enabled",
        "calendar_enabled",
        "maps_enabled",
        "health_enabled",
        "network_enabled",
        "exchange_enabled",
        "multilingual_enabled",
        "announcements_enabled",
    )

    # Fields of this form that an environment variable may force (see settings.INSTANCE_OVERRIDES).
    _SETTINGS_FIELDS = (
        "site_name",
        "tagline",
        "theme",
        "primary_color",
        "public_read",
        "registration_mode",
        "campaigns_enabled",
        "calendar_enabled",
        "maps_enabled",
        "health_enabled",
        "network_enabled",
        "exchange_enabled",
        "multilingual_enabled",
        "announcements_enabled",
    )

    def __init__(self, *args, locked=None, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)
        _lock(self, self._SETTINGS_FIELDS, locked or {})

    def clean_primary_color(self):
        color = normalize_hex(self.cleaned_data["primary_color"])
        if color is None:
            raise forms.ValidationError(_("Enter a colour such as #2563eb."))
        return color

    def accent_to_store(self) -> str:
        """The accent colour as kept in the database: empty when it is the theme's own, so that
        it keeps following the theme."""
        chosen = self.cleaned_data["primary_color"]
        # The colour of any theme counts: the picker fills the field with it when the theme
        # changes, and an untouched field must not turn into a choice.
        own_colours = {theme.accent for theme in THEMES.values()}
        return "" if chosen in own_colours else chosen

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_staff = user.is_superuser = True
        if commit:
            user.save()
        return user


class DiscordSetupForm(forms.Form):
    """Step 3, optional: sign-in with Discord."""

    APPLICATION_FIELDS = ("discord_client_id", "discord_secret")

    discord_client_id = forms.CharField(
        label=_("Discord client ID"), max_length=100, required=False
    )
    discord_secret = forms.CharField(
        label=_("Discord client secret"),
        max_length=200,
        required=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "off"}),
    )
    discord_id = forms.CharField(
        label=_("Your Discord user ID"),
        required=False,
        validators=[
            RegexValidator(r"^\d{15,25}$", _("A Discord ID is a long number."))
        ],
        help_text=_("Optional. Lets you sign in with Discord as this administrator."),
    )

    def __init__(self, *args, locked=None, **kwargs):
        super().__init__(*args, **kwargs)
        # What the environment already fixes is not asked.
        self.from_environment = [
            name for name in self.APPLICATION_FIELDS if name in (locked or {})
        ]
        for name in self.from_environment:
            del self.fields[name]
        _style(self)

    def clean(self):
        cleaned = super().clean()
        asked = [name for name in self.APPLICATION_FIELDS if name in self.fields]
        filled = [name for name in asked if cleaned.get(name)]
        if filled and len(filled) < len(asked):
            raise forms.ValidationError(
                _("Give both the Discord client ID and the client secret, or neither.")
            )
        return cleaned
