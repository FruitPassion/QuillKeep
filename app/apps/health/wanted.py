"""Wanted pages: what the texts of the wiki link to and nobody has written yet.

The texts of the pages are read from ``PageLink``; those of the sessions and of the calendar,
whose links are not recorded, when the list is asked for. GM notes and translations do not count.
"""

from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urlencode

from django.db.models import Model, Q
from django.urls import reverse

from campaigns.models import Session
from pages import wikilinks
from pages.models import PageLink
from pages.utils import links_in
from timeline.models import CalendarEntry


@dataclass(frozen=True)
class Source:
    """A text that holds the link."""

    model: type[Model]
    pk: int
    name: str


@dataclass
class Wanted:
    slug: str
    sources: dict = field(default_factory=dict)  # (model, pk) -> Source
    names: Counter = field(default_factory=Counter)  # written between brackets
    labels: Counter = field(default_factory=Counter)  # shown by the former "!page:"
    parent: int | None = None  # the folder the link named, if it exists

    @property
    def title(self) -> str:
        found = self.names or self.labels
        return found.most_common(1)[0][0] if found else self.slug


class _Collector:
    def __init__(self):
        self.wanted: dict[str, Wanted] = {}

    def add(self, source: Source, slug: str, name: str, label: str) -> None:
        folder, title = split_name(name)
        key = wanted_key(slug, title)
        wanted = self.wanted.setdefault(key, Wanted(slug))
        wanted.sources.setdefault((source.model, source.pk), source)
        if title:
            wanted.names[title] += 1
        else:
            wanted.labels[label] += 1
        if folder and wanted.parent is None:
            wanted.parent = wikilinks.resolve(folder)

    def read(self, model: type[Model], text: str, pk: int, name: str) -> None:
        for page_id, slug, written, label in links_in(text):
            if page_id is None:
                self.add(Source(model, pk, name), slug, written, label)


def _may_link(field_name: str) -> Q:
    """Spares the texts that cannot hold a link."""
    return Q(**{f"{field_name}__contains": "[["}) | Q(
        **{f"{field_name}__contains": "!page:"}
    )


def missing_page_links():
    """``(page, slug, name written, label)`` for each link of a page to one not written yet."""
    links = (
        PageLink.objects.filter(to_page=None)
        .select_related("from_page")
        .only("target_slug", "target_title", "label", "from_page__title")
        .order_by("from_page__title", "pk")
    )
    for link in links:
        # A record may be out of date (pages written in bulk, older versions): check again.
        if link.target_title:
            found = wikilinks.resolve(link.target_title, link.from_page_id)
        else:
            found = wikilinks.by_slug(link.target_slug)
        if found is None:
            yield link.from_page, link.target_slug, link.target_title, link.label


def split_name(name: str) -> tuple[str, str]:
    """``(folder, title)`` of "[[Folder/Title]]": the page to write is "Title", under "Folder"."""
    folder, _, title = name.rstrip("/").rpartition("/")
    return folder, title


def wanted_key(slug: str, title: str) -> str:
    """What makes two links name the same missing page: the address, or else the name (a name in
    a non-Latin script has no address)."""
    return slug.casefold() or f"name:{title.casefold()}"


def create_url(title: str, slug: str, parent: int | None) -> str:
    """The form of a new page, filled in with what the links say of it."""
    values = {"title": title[:200]}
    if slug:
        values["slug"] = slug[:200]
    if parent:
        values["parent"] = parent
    return f"{reverse('admin:pages_page_add')}?{urlencode(values)}"


def wanted_pages(config) -> list[Wanted]:
    """The most linked first. ``config``: the settings of the instance (modules that are on)."""
    collector = _Collector()

    for page, slug, written, label in missing_page_links():
        collector.add(Source(type(page), page.pk, page.title), slug, written, label)

    if config.campaigns_enabled:
        for session in Session.objects.filter(_may_link("content_md")).order_by("pk"):
            collector.read(Session, session.content_md, session.pk, str(session))

    if config.calendar_enabled:
        entries = (
            CalendarEntry.objects.filter(_may_link("description_md"))
            .select_related("calendar", "page", "session")
            .order_by("pk")
        )
        for entry in entries:
            # Not named after its session while the campaigns are hidden.
            entry.hide_session = not config.campaigns_enabled
            collector.read(CalendarEntry, entry.description_md, entry.pk, str(entry))

    return sorted(
        collector.wanted.values(),
        key=lambda wanted: (-len(wanted.sources), wanted.title.casefold()),
    )
