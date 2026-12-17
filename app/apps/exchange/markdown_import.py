"""Bring a world written elsewhere into the wiki: an Obsidian vault, or any folder of Markdown files.

``plan_import`` reads the files and says what would happen, without touching the wiki: that is
the preview. ``run_import`` does it, in one transaction.

* A folder becomes a page with no text of its own, and a file a page inside it. A note called like
  its folder (``Cities/Cities.md``, or ``Cities.md`` next to ``Cities/``) is the text of the folder.
* ``[[links]]`` are the wiki's own syntax and stay as they are, so do the names they point to: the
  title of a page is the name of its file. Links written ``[text](other-note.md)`` become
  ``[[Title|text]]``.
* The front matter gives ``title``, ``type``, ``tags`` and ``aliases``; the rest is dropped.
* The images a note shows (``![[map.png]]``, ``![](images/map.png)``) are stored as the images of the
  editor are, and the note points to them.
"""

import posixpath
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import unquote

import yaml
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils.text import slugify
from django.utils.translation import gettext as _

from core import versions
from core.utils.markdown_images import MAX_IMAGE_BYTES, ImageRejected, store_upload
from core.visibility import VIS_PRIVATE
from exchange.sources import (
    IMAGE_SUFFIXES,
    MAX_NOTE_BYTES,
    NOTE_SUFFIXES,
    ImportProblem,
    Vault,
    decode,
)
from pages import access, history, wikilinks
from pages.models import Page, PageLink, PageSlugAlias, Tag
from pages.reserved import reserved_root_slugs
from pages.utils import rebuild_page_links_for

SKIP, RENAME = "skip", "rename"

# Only what the wiki's own tables can hold.
MAX_SLUG = 200
MAX_TITLE = 200
MAX_TAG = 80
# The properties of a note: YAML can expand a few lines into gigabytes (anchors and aliases).
MAX_PROPERTIES_BYTES = 32 * 1024
FALLBACK_SLUG = "page"

# Words found in the ``type`` of a note, besides the keys of ``Page.type``.
TYPE_WORDS = {
    "character": "person",
    "npc": "person",
    "pnj": "person",
    "personnage": "person",
    "location": "place",
    "lieu": "place",
    "objet": "item",
    "organization": "org",
    "organisation": "org",
    "événement": "event",
    "evenement": "event",
    "monster": "creature",
    "créature": "creature",
    "religion": "faction",
    "spell": "power",
    "pouvoir": "power",
    "sort": "power",
    "technology": "tech",
    "technologie": "tech",
    "artifact": "tech",
    "artefact": "tech",
    "note": "generic",
}


# ---------------------------------------------------------------- reading one note


_FRONT_MATTER = re.compile(
    r"\A---[ \t]*\n(?:(.*?)\n)?(?:---|\.\.\.)[ \t]*(?:\n|\Z)", re.S
)


def split_front_matter(text: str) -> tuple[dict, str, bool]:
    """``(properties, the text without them, False if they could not be read)``."""
    found = _FRONT_MATTER.match(text)
    if not found:
        return {}, text, True
    body = text[found.end() :].lstrip("\n")
    block = found.group(1) or ""
    if len(block.encode()) > MAX_PROPERTIES_BYTES:
        return {}, body, False
    try:
        # An alias ("*name") lets a few bytes stand for a list that holds itself many times over:
        # flattened below, it would fill the memory. Properties written by hand never use one.
        if any(isinstance(event, yaml.AliasEvent) for event in yaml.parse(block)):
            return {}, body, False
        properties = yaml.safe_load(block)
    except yaml.YAMLError:
        return {}, body, False
    if properties is None:
        return {}, body, True
    if not isinstance(properties, dict):
        # Not properties: a rule at the top of the text, then another further down.
        return {}, text, True
    return (
        {str(key).strip().casefold(): value for key, value in properties.items()},
        body,
        True,
    )


def _words(value, separator: str, split: bool = True) -> list[str]:
    """A property that is a list, or a text of items cut at ``separator``. The items of a list
    are kept whole: "north pole" is one tag."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = [part for item in value for part in _words(item, separator, False)]
    elif split:
        items = re.split(separator, str(value))
    else:
        items = [str(value)]
    return [item.strip() for item in items if item.strip()]


def _unique(items: list[str]) -> list[str]:
    seen, kept = set(), []
    for item in items:
        if item.casefold() not in seen:
            seen.add(item.casefold())
            kept.append(item)
    return kept


def page_type(value) -> str | None:
    """The ``Page.type`` a property names (a key, an English or French word), or None."""
    word = str(value).strip().casefold()
    if word in dict(Page.TYPE_CHOICES):
        return word
    return TYPE_WORDS.get(word)


def name_slug(name: str) -> str:
    """The address a name makes, empty when it has no letter the address can hold."""
    return slugify(name)[:MAX_SLUG].strip("-_")


def make_slug(name: str) -> str:
    """The address of a page called ``name``: a page must have one, an alias need not."""
    return name_slug(name) or FALLBACK_SLUG


# ---------------------------------------------------------------- the plan


@dataclass
class PlannedPage:
    parts: tuple[
        str, ...
    ]  # names of the folders, then of the page, as written in the files
    title: str
    is_folder: bool = False
    note: str | None = None  # path of the file that holds its text
    body: str = ""
    type: str = Page.TYPE_GENERIC
    tags: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    parent: "PlannedPage | None" = None
    slug: str = ""
    path: str = ""  # address in the wiki, from its root
    existing: Page | None = (
        None  # the page that is already there (a folder that is reused)
    )
    skipped: bool = False
    images: set[str] = field(default_factory=set)

    @property
    def is_new(self) -> bool:
        return not self.skipped and self.existing is None


@dataclass
class Conflict:
    title: str
    slug: str
    skipped: bool  # else: imported under another address


@dataclass
class Plan:
    parent: Page | None
    visibility: str
    on_conflict: str
    pages: list[PlannedPage] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unresolved: Counter = field(
        default_factory=Counter
    )  # name of a link -> times written
    images: dict[str, set[int]] = field(
        default_factory=dict
    )  # file -> ids of its pages
    ignored: int = 0  # files that are neither notes nor images

    def _count(self, folder: bool) -> int:
        return sum(1 for page in self.pages if page.is_new and page.is_folder == folder)

    @property
    def new_pages(self) -> int:
        return self._count(False)

    @property
    def new_folders(self) -> int:
        return self._count(True)

    @property
    def reused_folders(self) -> int:
        return sum(1 for page in self.pages if page.existing is not None)

    @property
    def unresolved_list(self) -> list[tuple[str, int]]:
        """The links that lead nowhere, the most written first (for the templates, where a
        ``Counter`` answers 0 to any name)."""
        return self.unresolved.most_common()

    @property
    def skipped(self) -> list[Conflict]:
        return [conflict for conflict in self.conflicts if conflict.skipped]

    @property
    def renamed(self) -> list[Conflict]:
        return [conflict for conflict in self.conflicts if not conflict.skipped]


def _read_note(page: PlannedPage, text: str, plan: Plan):
    """Takes the properties of a note, and its text."""
    properties, body, readable = split_front_matter(text)
    if not readable:
        plan.warnings.append(
            _(
                "The properties at the top of %(file)s could not be read: they were left out."
            )
            % {"file": page.note}
        )
    page.body = body
    if title := str(properties.get("title") or "").strip():
        stem = page.title
        page.title = unicodedata.normalize("NFC", title)[:MAX_TITLE]
        # Links written with the name of the file must still find the page.
        if stem.casefold() != page.title.casefold():
            page.aliases.append(stem)
    if (kind := properties.get("type")) not in (None, ""):
        known = page_type(kind)
        if known is None:
            plan.warnings.append(
                _("%(file)s: the type “%(type)s” is not known, the page has no type.")
                % {"file": page.note, "type": kind}
            )
        else:
            page.type = known
    tags = [
        tag.lstrip("#").strip()
        for key in ("tags", "tag")
        for tag in _words(properties.get(key), r"[,\s]+")
    ]
    page.tags = _unique([tag[:MAX_TAG] for tag in tags if tag.lstrip("#")])
    aliases = [
        alias
        for key in ("aliases", "alias")
        for alias in _words(properties.get(key), r",")
    ]
    page.aliases = _unique([*page.aliases, *aliases])


def _dirs_of(note: str) -> tuple[str, ...]:
    return tuple(note.split("/")[:-1])


def _folder_notes(notes: list[str]) -> dict[tuple[str, ...], str]:
    """The note that is the text of each folder: one called like it, inside or next to it."""
    folders = {
        _dirs_of(note)[: depth + 1]
        for note in notes
        for depth in range(len(_dirs_of(note)))
    }
    found: dict[tuple[str, ...], str] = {}
    for note in notes:
        *dirs, name = note.split("/")
        stem = posixpath.splitext(name)[0]
        inside = (
            tuple(dirs) if dirs and dirs[-1].casefold() == stem.casefold() else None
        )
        beside = (*dirs, stem) if (*dirs, stem) in folders else None
        for folder in (inside, beside):
            if folder is not None and folder not in found:
                found[folder] = note
                break
    return found


def _lookup_key(path: str) -> str:
    return unicodedata.normalize("NFC", posixpath.normpath(path)).casefold()


class _Names:
    """What the pages are called, to write links to them and to tell which ones lead nowhere."""

    def __init__(self, planned: list[PlannedPage]):
        titles = Counter(
            title.casefold() for title in Page.objects.values_list("title", flat=True)
        )
        titles.update(page.title.casefold() for page in planned if page.is_new)
        self.title_counts = titles
        self.known: set[str] = set()
        for slug in [
            *Page.objects.values_list("slug", flat=True),
            *PageSlugAlias.objects.values_list("slug", flat=True),
        ]:
            self.known.add(_name_key(slug))
        self.known.update(self.title_counts)
        for page in planned:
            if page.skipped:
                continue
            self.known.update((_name_key(page.title), _name_key(page.slug)))
            self.known.update(_name_key(name_slug(alias)) for alias in page.aliases)
        self.known.discard("")

    def knows(self, name: str) -> bool:
        name = name.strip().rstrip("/").rsplit("/", 1)[-1]
        return _name_key(name) in self.known or _name_key(name_slug(name)) in self.known

    def reference(self, page: PlannedPage, text: str) -> str:
        """A ``[[link]]`` to ``page``, showing ``text``."""
        title = page.existing.title if page.existing else page.title
        shown = (text or title).replace("[", "(").replace("]", ")")
        writable = not set("[]|#") & set(title)
        if self.title_counts[title.casefold()] == 1 and writable:
            target = title
        else:
            target = f"/{page.path}"
        if target == shown:
            return f"[[{target}]]"
        return f"[[{target}|{shown}]]"


def _name_key(name: str) -> str:
    return unicodedata.normalize("NFC", " ".join(name.split())).casefold()


# What is not text of the note: code, in which nothing is a link nor an image.
_CODE = re.compile(
    r"(?sm)^[ ]{0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n.*?(?:^[ ]{0,3}(?P=fence)[`~]*[ \t]*$|\Z)"
    r"|(?-s:(?P<tick>`+)(?!`).+?(?<!`)(?P=tick)(?!`))"
)
_EMBED = re.compile(wikilinks.EMBED_PATTERN)
_IMAGE = re.compile(r'!\[([^\]\n]*)\]\((<[^>\n]+>|[^)\s]+)(?:\s+"[^"\n]*")?\)')
_LINK = re.compile(r'(?<!!)\[([^\[\]\n]*)\]\((<[^>\n]+>|[^)\s]+)(?:\s+"[^"\n]*")?\)')
_WIKILINK = re.compile(wikilinks.WIKILINK_PATTERN)
_SCHEME = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.\-]*:|//)")


def _prose(text: str, convert) -> str:
    """``text`` with ``convert`` applied to everything that is not code."""
    out, last = [], 0
    for code in _CODE.finditer(text):
        out.append(convert(text[last : code.start()]))
        out.append(code.group())
        last = code.end()
    out.append(convert(text[last:]))
    return "".join(out)


@dataclass
class Trace:
    """What the text of one note refers to."""

    images: set[str] = field(default_factory=set)
    missing: list[str] = field(
        default_factory=list
    )  # images that are not in the folder
    embeds: list[str] = field(
        default_factory=list
    )  # ``![[note]]``: shown as the name only
    unresolved: list[str] = field(
        default_factory=list
    )  # ``[[links]]`` that lead nowhere


class Converter:
    """Rewrites the text of the notes: images and links written for other tools."""

    def __init__(self, vault: Vault, pages: list[PlannedPage], names: _Names, url_for):
        self.names = names
        self.url_for = url_for  # path of an image file -> address in the wiki, or None
        self.images = {
            _lookup_key(path): path for path in vault.paths if _is_image(path)
        }
        self.by_name: dict[str, list[str]] = {}
        for path in self.images.values():
            self.by_name.setdefault(_lookup_key(posixpath.basename(path)), []).append(
                path
            )
        self.notes = {
            _lookup_key(page.note): page
            for page in pages
            if page.note and not page.skipped
        }

    # -- finding files ----------------------------------------------------------------------

    def _image(self, name: str, folder: str, relative_first: bool) -> str | None:
        name = name.strip().replace("\\", "/")
        here, top = posixpath.join(folder, name), name
        for candidate in (here, top) if relative_first else (top, here):
            if found := self.images.get(_lookup_key(candidate)):
                return found
        # Obsidian finds a file by its name alone, wherever it is: the nearest one wins.
        matches = self.by_name.get(_lookup_key(posixpath.basename(name)), [])
        if not matches:
            return None
        return min(matches, key=lambda path: (_distance(folder, path), path))

    def _note(self, target: str, folder: str) -> PlannedPage | None:
        path = posixpath.join(folder, target)
        return self.notes.get(_lookup_key(path)) or self.notes.get(
            _lookup_key(path + ".md")
        )

    # -- rewriting --------------------------------------------------------------------------

    def convert(self, page: PlannedPage, text: str) -> tuple[str, Trace]:
        trace = Trace()
        folder = posixpath.dirname(page.note or "")

        def embed(match):
            target, _bar, option = match.group(1).partition("|")
            target = target.partition("#")[0].strip()
            if posixpath.splitext(target)[1].casefold() not in IMAGE_SUFFIXES:
                trace.embeds.append(target)
                return match.group()
            return self._picture(trace, target, folder, False, option.strip(), None)

        def image(match):
            target = unquote(match.group(2).strip("<>"))
            if (
                _SCHEME.match(target)
                or posixpath.splitext(target)[1].casefold() not in IMAGE_SUFFIXES
            ):
                return match.group()
            return self._picture(trace, target, folder, True, "", match)

        def link(match):
            target = unquote(match.group(2).strip("<>"))
            if target.startswith("#") or _SCHEME.match(target):
                return match.group()
            path, _hash, section = target.partition("#")
            found = self._note(path, folder) if path else None
            if found is None:
                return match.group()
            reference = self.names.reference(found, match.group(1).strip())
            if section.strip():
                inner = reference[2:-2]
                name, bar, shown = inner.partition("|")
                reference = f"[[{name}#{section.strip()}{bar}{shown}]]"
            return reference

        def convert(chunk):
            # Images first: what they become is not read again as a link.
            chunk = _IMAGE.sub(image, chunk)
            chunk = _EMBED.sub(embed, chunk)
            return _LINK.sub(link, chunk)

        converted = _prose(text, convert)

        def look(chunk):
            for written in _WIKILINK.finditer(chunk):
                name = wikilinks.parse(written.group(1)).name
                if name and not self.names.knows(name):
                    trace.unresolved.append(name)
            return chunk

        _prose(converted, look)
        return converted, trace

    def _picture(self, trace, target, folder, relative_first, option, match):
        found = self._image(target, folder, relative_first)
        if found is None:
            trace.missing.append(target)
            return match.group() if match else f"![[{target}]]"
        trace.images.add(found)
        url = self.url_for(found)
        if url is None:  # it could not be stored
            return match.group() if match else f"![[{target}]]"
        if match:
            return f"![{match.group(1)}]({url})"
        width = re.fullmatch(r"(\d+)(?:x\d+)?", option)
        alt = "" if width else option.replace("[", "(").replace("]", ")")
        alt = alt or posixpath.splitext(posixpath.basename(found))[0]
        attributes = f'{{: width="{width.group(1)}" }}' if width else ""
        return f"![{alt}]({url}){attributes}"


def _is_image(path: str) -> bool:
    return posixpath.splitext(path)[1].casefold() in IMAGE_SUFFIXES


def _distance(folder: str, path: str) -> int:
    """How far a file is from a folder, in steps up and down the tree."""
    here = [part for part in folder.split("/") if part]
    there = path.split("/")[:-1]
    shared = 0
    for a, b in zip(here, there):
        if a != b:
            break
        shared += 1
    return len(here) - shared + len(there) - shared


# ---------------------------------------------------------------- planning


def plan_import(
    vault: Vault,
    parent: Page | None = None,
    visibility: str = VIS_PRIVATE,
    on_conflict: str = SKIP,
) -> Plan:
    """What importing ``vault`` (under the page ``parent``, or at the root) would do."""
    plan = Plan(parent=parent, visibility=visibility, on_conflict=on_conflict)

    notes = []
    for path in vault.paths:
        suffix = posixpath.splitext(path)[1].casefold()
        if suffix in NOTE_SUFFIXES:
            if vault.sizes[path] > MAX_NOTE_BYTES:
                plan.warnings.append(
                    _("%(file)s is too large to be a page: it was left out.")
                    % {"file": path}
                )
            else:
                notes.append(path)
        elif suffix not in IMAGE_SUFFIXES:
            plan.ignored += 1

    folder_notes = _folder_notes(notes)
    consumed = set(folder_notes.values())
    folders: dict[tuple[str, ...], PlannedPage] = {}
    for note in notes:
        dirs = _dirs_of(note)
        for depth in range(1, len(dirs) + 1):
            folder = dirs[:depth]
            if folder not in folders:
                folders[folder] = PlannedPage(
                    parts=folder, title=folder[-1], is_folder=True
                )
    for folder, page in folders.items():
        page.parent = folders.get(folder[:-1])
        if note := folder_notes.get(folder):
            page.note = note
            _read_note(page, decode(vault.read(note)), plan)
    files = []
    for note in notes:
        if note in consumed:
            continue
        stem = posixpath.splitext(note.split("/")[-1])[0]
        page = PlannedPage(
            parts=(*_dirs_of(note), stem), title=stem[:MAX_TITLE], note=note
        )
        page.parent = folders.get(_dirs_of(note))
        _read_note(page, decode(vault.read(note)), plan)
        files.append(page)
    # Parents first, so that every page finds its parent made.
    plan.pages = sorted(
        [*folders.values(), *files],
        key=lambda page: (len(page.parts), [part.casefold() for part in page.parts]),
    )

    _give_addresses(plan)

    names = _Names(plan.pages)
    converter = Converter(
        vault, plan.pages, names, lambda path: "/media/markdown_images/image.webp"
    )
    for page in plan.pages:
        if page.skipped or not page.body:
            continue
        _text, trace = converter.convert(page, page.body)
        page.images = trace.images
        for path in trace.images:
            plan.images.setdefault(path, set()).add(id(page))
        plan.unresolved.update(trace.unresolved)
        for name in dict.fromkeys(trace.missing):
            plan.warnings.append(
                _("%(file)s: the image “%(image)s” is not in the folder.")
                % {"file": page.note, "image": name}
            )
        for name in dict.fromkeys(trace.embeds):
            plan.warnings.append(
                _(
                    "%(file)s: “%(name)s” is embedded, which the wiki cannot do: it is kept as written."
                )
                % {"file": page.note, "name": name}
            )
    return plan


def _give_addresses(plan: Plan):
    """The address of every page: its name as a slug, made different from its neighbours'."""
    reserved = reserved_root_slugs()
    taken: dict[
        int, set[str]
    ] = {}  # id of the planned parent (0: top) -> addresses used
    stored: dict[
        int | None, dict[str, Page]
    ] = {}  # id of a page of the wiki -> its children

    def children_of(page: Page | None) -> dict[str, Page]:
        key = page.pk if page else None
        if key not in stored:
            stored[key] = {
                child.slug: child
                for child in Page.objects.filter(parent=page).defer("content_md")
            }
        return stored[key]

    for page in plan.pages:
        above = page.parent
        # Where the page goes in the wiki: under the page the import is made under (or at the
        # root), or under a folder that is already there. Under a new folder, nothing is there.
        if above is None:
            in_wiki = children_of(plan.parent)
        elif above.existing is not None:
            in_wiki = children_of(above.existing)
        else:
            in_wiki = {}
        at_root = above is None and plan.parent is None
        used = taken.setdefault(id(above), set())
        base = make_slug(page.parts[-1] if page.is_folder else page.title)

        slug = base
        if base in in_wiki and base not in used:
            found = in_wiki[base]
            if page.is_folder:
                page.existing = (
                    found  # the folder is already there: its pages go inside it
                )
                if page.body.strip():
                    plan.conflicts.append(Conflict(page.title, base, skipped=True))
                    page.body = ""
            elif plan.on_conflict == SKIP:
                page.skipped = True
                plan.conflicts.append(Conflict(page.title, base, skipped=True))
        if not page.skipped and page.existing is None:
            number = 1
            while slug in used or slug in in_wiki or (at_root and slug in reserved):
                number += 1
                suffix = f"-{number}"
                slug = base[: MAX_SLUG - len(suffix)] + suffix
            if slug != base:
                plan.conflicts.append(Conflict(page.title, slug, skipped=False))
        page.slug = page.existing.slug if page.existing else slug
        if not page.skipped:
            used.add(page.slug)
        above_path = above.path if above else (plan.parent.path if plan.parent else "")
        page.path = f"{above_path}/{page.slug}".lstrip("/")


# ---------------------------------------------------------------- doing it


@dataclass
class Result:
    pages: int = 0
    folders: int = 0
    images: int = 0
    skipped: list[Conflict] = field(default_factory=list)
    renamed: list[Conflict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unresolved: Counter = field(default_factory=Counter)
    first_page: Page | None = None

    @property
    def unresolved_list(self) -> list[tuple[str, int]]:
        return self.unresolved.most_common()


def _tag(name: str, cache: dict[str, Tag]) -> Tag:
    key = name.casefold()
    if key not in cache:
        slug = make_slug(name)[:100]
        tag = (
            Tag.objects.filter(name__iexact=name).first()
            or Tag.objects.filter(slug=slug).first()
        )
        if tag is None:
            number, unique = 1, slug
            while Tag.objects.filter(slug=unique).exists():
                number += 1
                unique = f"{slug[:90]}-{number}"
            tag = Tag.objects.create(name=name, slug=unique)
        cache[key] = tag
    return cache[key]


def _store_images(vault: Vault, plan: Plan, user, result: Result, stored: list[str]):
    """Keeps the images the pages show: path in the folder -> address in the wiki."""
    urls: dict[str, str] = {}
    for path in sorted(plan.images):
        if vault.sizes[path] > MAX_IMAGE_BYTES:  # said before it is read into memory
            result.warnings.append(
                f"{path}: {_('This image is too large (20 MB at most).')}"
            )
            continue
        upload = SimpleUploadedFile(posixpath.basename(path), vault.read(path))
        try:
            image = store_upload(upload, user)
        except ImageRejected as rejected:
            result.warnings.append(f"{path}: {rejected}")
            continue
        stored.append(image.file.name)
        urls[path] = image.file.url
    result.images = len(urls)
    return urls


def run_import(vault: Vault, plan: Plan, user=None) -> Result:
    """Creates what ``plan`` describes. All or nothing: a page that cannot be made undoes the rest."""
    result = Result(
        skipped=plan.skipped,
        renamed=plan.renamed,
        warnings=list(plan.warnings),
    )
    stored: list[str] = []
    try:
        with transaction.atomic():
            urls = _store_images(vault, plan, user, result, stored)
            names = _Names(plan.pages)
            converter = Converter(vault, plan.pages, names, urls.get)
            tags: dict[str, Tag] = {}
            made: dict[int, Page] = {}
            for planned in plan.pages:
                if planned.skipped:
                    continue
                if planned.existing is not None:
                    made[id(planned)] = planned.existing
                    continue
                above = made[id(planned.parent)] if planned.parent else plan.parent
                text, _trace = converter.convert(planned, planned.body)
                page = Page.objects.create(
                    title=planned.title,
                    slug=planned.slug,
                    parent=above,
                    content_md=text,
                    type=planned.type,
                    visibility=plan.visibility,
                    nav_group=above.nav_group if above else None,
                )
                made[id(planned)] = page
                page.tags.add(*(_tag(name, tags) for name in planned.tags))
                for alias in planned.aliases:
                    slug = name_slug(alias)
                    if slug and slug != page.slug:
                        PageSlugAlias.objects.get_or_create(
                            slug=slug, defaults={"page": page}
                        )
                history.record(page.pk, author=user)
                if planned.is_folder:
                    result.folders += 1
                else:
                    result.pages += 1
                    result.first_page = result.first_page or page
            created = [page.pk for planned, page in _created(plan, made)]
            # A link written with a name that an alias gives was made before the alias was.
            unlinked = PageLink.objects.filter(from_page__in=created, to_page=None)
            for page in Page.objects.filter(pk__in=unlinked.values("from_page")):
                rebuild_page_links_for(page)
            for name, count in _unresolved(created):
                result.unresolved[name] = count
    except BaseException:
        # What the transaction undid is no longer in the database, but the caches have seen it.
        for name in stored:
            default_storage.delete(name)
        access.bump()
        versions.links.bump()
        versions.graph.bump()
        raise
    return result


def _created(plan: Plan, made: dict[int, Page]):
    for planned in plan.pages:
        if planned.is_new and id(planned) in made:
            yield planned, made[id(planned)]


def _unresolved(created: list[int]):
    """The links of the new pages that lead nowhere, as written: ``(name, times)``."""
    rows = PageLink.objects.filter(
        from_page__in=created, to_page__isnull=True
    ).values_list("target_title", "target_slug")
    counts = Counter(title or slug for title, slug in rows)
    return counts.most_common()


def page_at(path: str) -> Page | None:
    """The page at an address such as ``world/cities`` (``None`` for the top of the wiki)."""
    segments = [part for part in path.strip().strip("/").split("/") if part]
    page = None
    for slug in segments:
        page = Page.objects.filter(parent=page, slug=slug).first()
        if page is None:
            raise ImportProblem(
                _("There is no page at “%(path)s”.") % {"path": path.strip()}
            )
    return page
