"""What can be translated: the texts of each model, by label (``app.model``).

The field of the model keeps the text in the main language of the site (``default_language``);
the other languages are in ``Translation`` rows. Slugs are shared by all the languages.

``primary`` is the field whose absence makes a page say "not available in your language yet": the
body of a page, not its title (a title falls back silently).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    fields: tuple[str, ...]
    primary: str = ""


REGISTRY: dict[str, Spec] = {
    "pages.page": Spec(("title", "content_md"), primary="content_md"),
    "pages.pagetemplate": Spec(
        ("name", "description", "content_md"), primary="content_md"
    ),
    "pages.tag": Spec(("name", "description"), primary="name"),
    "pages.navgroup": Spec(("name",)),
    "pages.relation": Spec(("description",)),
    "campaigns.campaign": Spec(("title", "description"), primary="description"),
    "campaigns.session": Spec(("title", "content_md"), primary="content_md"),
    "maps.map": Spec(("title",)),
    "maps.mapmarker": Spec(("title", "description")),
    "maps.mapmarkericon": Spec(("name",)),
    "timeline.calendar": Spec(("name", "epoch_label")),
    "timeline.calendarmonth": Spec(("name",)),
    "timeline.calendarentry": Spec(("title", "description_md")),
    "timeline.era": Spec(("name", "abbrev", "description")),
    "timeline.season": Spec(("name",)),
    "setup.instancesettings": Spec(
        ("site_name", "tagline", "meta_description", "footer_text")
    ),
}


def spec_for(model) -> Spec | None:
    return REGISTRY.get(model._meta.label_lower)


def registered_models():
    """The model classes of the registry (those whose app is installed)."""
    from django.apps import apps

    return [apps.get_model(label) for label in REGISTRY]
