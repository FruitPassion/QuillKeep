import hashlib
import re
import threading
import xml.etree.ElementTree as etree
from html import escape

import bleach
from django.core.cache import cache as django_cache
from django.utils.translation import gettext
from markdown import Markdown
from markdown.blockprocessors import BlockProcessor
from markdown.extensions.admonition import AdmonitionExtension, AdmonitionProcessor
from markdown.treeprocessors import Treeprocessor

from core import versions
from setup.languages import render_key
from setup.modules import MAPS, is_enabled

# Extensions that do not depend on who reads: see ``_extensions`` for the GM notes.
_MD_EXTENSIONS = [
    "extra",
    "toc",
    "codehilite",
    "sane_lists",
    "attr_list",
]

# ------------------------------------------------------------------ GM notes
#
#   :::gm Optional title
#   Text that only game masters see.
#   :::
#
# The opening and closing lines bound the note (no indentation to count). The older form, an
# admonition of type "gm" with its text indented by four spaces, still works:
#
#   !!! gm "Optional title"
#       Text that only game masters see.
#
# Both give a <div class="gm">. Whoever may not read it never receives it: the block is removed
# from the parsed tree (so exactly what the parser understood as a note goes, however it is
# nested), not filtered out of the HTML afterwards. A note that is never closed runs to the end of
# the page: forgetting the closing line hides too much rather than leaking.
GM_CLASS = "gm"


def _is_gm_note(element) -> bool:
    return element.tag == "div" and GM_CLASS in element.get("class", "").split()


class _GMAdmonitionProcessor(AdmonitionProcessor):
    def get_class_and_title(self, match):
        klass, title = super().get_class_and_title(match)
        if GM_CLASS in klass.split() and match.group(2) in (None, ""):
            # Always a title: it carries the "for game masters only" label of the box.
            title = gettext("GM note")
        return klass, title


_FENCE_OPENING = re.compile(
    r"(?:^|\n)[ ]{0,3}:::[ \t]*gm(?![\w-])[ \t]*(?P<title>[^\n]*?)[ \t]*(?:\n|$)",
    re.IGNORECASE,
)
_FENCE_CLOSING = re.compile(r"^[ ]{0,3}:::[ \t]*$", re.MULTILINE)
# The text-level cleaning is looser than the parser (any indentation): it may take out too much,
# never too little.
_LOOSE_OPENING = re.compile(r"^\s*:::[ \t]*gm(?![\w-])", re.IGNORECASE)
_LOOSE_CLOSING = re.compile(r"^\s*:::[ \t]*$")


class _GMFenceProcessor(BlockProcessor):
    """``:::gm Title`` ... ``:::``, a note bounded by its two lines."""

    def test(self, parent, block):
        return bool(_FENCE_OPENING.search(block))

    def run(self, parent, blocks):
        block = blocks.pop(0)
        opening = _FENCE_OPENING.search(block)
        before = block[: opening.start()]
        if before.strip():
            self.parser.parseBlocks(parent, [before])

        title = opening["title"].strip()
        if len(title) >= 2 and title[0] == title[-1] and title[0] in "\"'":
            title = title[1:-1].strip()

        # The note goes on over blank lines (the parser cut the text there) up to the closing line.
        chunk, body, after = block[opening.end() :], [], ""
        while True:
            closing = _FENCE_CLOSING.search(chunk)
            if closing:
                body.append(chunk[: closing.start()])
                after = chunk[closing.end() :]
                break
            body.append(chunk)
            if not blocks:
                break  # never closed: to the end
            chunk = blocks.pop(0)

        # Not yet "admonition": the admonition processor would take the indented block that
        # follows for the rest of this note. The labeler below gives it that class.
        note = etree.SubElement(parent, "div")
        note.set("class", GM_CLASS)
        heading = etree.SubElement(note, "p")
        heading.text = title or gettext("GM note")
        heading.set("class", "admonition-title")
        self.parser.parseChunk(note, "\n\n".join(body))

        if after.strip("\n"):
            blocks.insert(0, after.lstrip("\n"))


class _GMNotesLabeler(Treeprocessor):
    """Tells the reader who the note is for, whatever the language of the note."""

    def run(self, root):
        label = gettext("Visible to game masters only")
        for node in root.iter("div"):
            if not _is_gm_note(node):
                continue
            node.set("class", "admonition gm")
            if len(node) and node[0].tag == "p":
                # The title: the stylesheet reads the label from it with attr().
                node[0].set("data-gm-label", label)


class _GMNotesRemover(Treeprocessor):
    def run(self, root):
        def prune(node):
            for child in list(node):
                if _is_gm_note(child):
                    node.remove(child)
                else:
                    prune(child)

        prune(root)


class _GMAdmonitionExtension(AdmonitionExtension):
    def __init__(self, gm_notes: bool, **kwargs):
        self.gm_notes = gm_notes
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        md.registerExtension(self)
        md.parser.blockprocessors.register(
            _GMAdmonitionProcessor(md.parser), "admonition", 105
        )
        md.parser.blockprocessors.register(
            _GMFenceProcessor(md.parser), "gm_fence", 106
        )
        if self.gm_notes:
            md.treeprocessors.register(_GMNotesLabeler(md), "gm_notes_labeler", 25)
        else:
            # Before the inline and "toc" processors: nothing of a removed note is left in the page.
            md.treeprocessors.register(_GMNotesRemover(md), "gm_notes_remover", 25)


def _extensions(gm_notes: bool):
    return [*_MD_EXTENSIONS, _GMAdmonitionExtension(gm_notes)]


_GM_OPENING = re.compile(
    r"^(?P<prefix>(?:[ \t]*>)*)(?P<indent>[ \t]*)!!! ?"
    r"(?P<classes>[\w\-]+(?: +[\w\-]+)*)(?: +\".*?\")? *$",
    re.IGNORECASE,
)
_QUOTE_PREFIX = re.compile(r"^(?:[ \t]*>)*")


def _body_indent(line: str) -> int | None:
    """Indentation of a line after its blockquote marks; None for a blank line."""
    text = line[_QUOTE_PREFIX.match(line).end() :].expandtabs(4)
    if not text.strip():
        return None
    return len(text) - len(text.lstrip())


def strip_gm_notes(md_text: str) -> str:
    """The Markdown source without its GM notes, for what is not rendered (thumbnails, links).

    Best effort on the text; what a reader sees is decided by ``render_markdown``.
    """
    lines = (md_text or "").split("\n")
    kept, i = [], 0
    while i < len(lines):
        if _LOOSE_OPENING.match(lines[i]):
            i += 1  # to the closing line, or to the end of the text if there is none
            while i < len(lines) and not _LOOSE_CLOSING.match(lines[i]):
                i += 1
            i += 1
            continue
        opening = _GM_OPENING.match(lines[i])
        if not opening or GM_CLASS not in opening["classes"].lower().split():
            kept.append(lines[i])
            i += 1
            continue
        base = len(opening["indent"].expandtabs(4))
        i += 1
        while i < len(lines):
            indent = _body_indent(lines[i])
            if (
                indent is None
            ):  # blank: inside the note only if an indented line follows
                j = i
                while j < len(lines) and _body_indent(lines[j]) is None:
                    j += 1
                if j < len(lines) and _body_indent(lines[j]) > base:
                    i = j
                    continue
                break
            if indent <= base:
                break
            i += 1
    return "\n".join(kept)


def plain_text(md_text: str) -> str:
    """The text a reader without GM rights would read, without markup (for the search index)."""
    from html import unescape

    from django.utils.html import strip_tags

    return unescape(strip_tags(render_markdown(md_text or "")))


_ALLOWED_TAGS = bleach.sanitizer.ALLOWED_TAGS.union(
    {
        "p",
        "pre",
        "code",
        "span",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "table",
        "thead",
        "tbody",
        "tr",
        "th",
        "td",
        "ul",
        "ol",
        "li",
        "i",
        "blockquote",
        "hr",
        "img",
        "details",
        "summary",
        "div",
    }
)


_ALLOWED_ATTRS = {
    **bleach.sanitizer.ALLOWED_ATTRIBUTES,
    "img": {"src", "alt", "title", "class", "width", "height", "loading", "decoding"},
    "a": ["href", "title", "target", "rel", "class", "data-page-id"],
    "p": ["data-gm-label"],
    "i": ["class", "aria-hidden"],
    "div": ["id", "class"]
    + [f"data-{k}" for k in ["map", "lat", "lng", "zoom", "geojson", "error"]],
}

MAP_RE = re.compile(r"!map:([a-zA-Z0-9_-]{1,100})")
# The slug stops at the first character a slug cannot hold: "see !page:The keep:the-keep." works.
PAGE_MENTION_RE = re.compile(r"!page:([^:\n]+):([\w-]+)")


def _replace_page_mentions(text: str) -> str:
    from pages.models import Page, PageSlugAlias

    mentions = PAGE_MENTION_RE.findall(text)
    if not mentions:
        return text
    # One query for all the mentions (and one more for the old slugs), not one per mention.
    slugs = {slug.strip() for _label, slug in mentions}
    pages = {}
    for page in Page.objects.filter(slug__in=slugs).order_by("-pk"):
        pages[page.slug] = page  # the oldest wins when a slug is used in several places
    if missing := slugs - pages.keys():
        for alias in PageSlugAlias.objects.filter(slug__in=missing).select_related(
            "page"
        ):
            pages.setdefault(alias.slug, alias.page)

    def repl(m):
        label = m.group(1).strip()
        page = pages.get(m.group(2).strip())
        if page is None:
            return f'<a href="#" class="page-missing">{label}</a>'
        return f'<a href="{page.get_absolute_url()}" class="wikilink" data-page-id="{page.id}">{label}</a>'

    return PAGE_MENTION_RE.sub(repl, text)


def _replace_map_shortcodes(md_text: str) -> str:
    from maps.models import Map

    slugs = set(MAP_RE.findall(md_text))
    if not slugs:
        return md_text
    # With the maps module off, no table is read and no map is embedded (so no Leaflet is loaded).
    maps = (
        {m.slug: m for m in Map.objects.filter(slug__in=slugs)}
        if is_enabled(MAPS)
        else {}
    )
    # Shown by the script of the page if the map cannot be loaded (it has no catalogue of its own).
    error = escape(gettext("The map could not be loaded."), quote=True)

    def repl(m):
        slug = m.group(1)
        mp = maps.get(slug)
        if mp is None:
            label = gettext("Map not found: %(slug)s") % {"slug": slug}
            return f'<span class="map-missing">[{label}]</span>'
        return (
            f'<div class="map-embed" '
            f'data-map="{mp.slug}" '
            f'data-map-id="{mp.id}" '
            f'data-error="{error}">'
            f"<!-- Map: {mp.title} -->"
            f"</div>"
        )

    return MAP_RE.sub(repl, md_text)


def lazy_image_html(html_text: str) -> str:
    return re.sub(
        r'<img ([^>]*?)src="([^"]+)"([^>]*?)>',
        r'<img \1src="\2" loading="lazy"\3>',
        html_text,
    )


def lazy_link_html(html_text: str) -> str:
    # Add target="_blank" and rel="noopener noreferrer" to external links and
    pattern = (
        r'<a(?![^>]*\bclass="[^"]*\bwikilink\b[^"]*")([^>]*?)href="([^"]+)"([^>]*?)>'
    )
    replacement = (
        r'<a\1href="\2" class="external-link" target="_blank" '
        r'rel="noopener noreferrer"\3>'
    )
    html = re.sub(pattern, replacement, html_text)
    html = re.sub(
        r'(<a[^>]*class="external-link"[^>]*>)(.*?)(</a>)',
        r'\1\2 <i class="fa fa-external-link-alt font-sm" aria-hidden="true"></i>\3',
        html,
    )
    return html


_converters = threading.local()


def _converter(gm_notes: bool) -> Markdown:
    """The converter of this thread (they are not thread-safe), reset for a new text.

    Building one loads and wires every extension: a part of the cost of a page, not worth paying
    again for each text.
    """
    cache = _converters.__dict__.setdefault("by_mode", {})
    md = cache.get(gm_notes)
    if md is None:
        md = cache[gm_notes] = Markdown(
            extensions=_extensions(gm_notes), output_format="xhtml"
        )
    md.reset()
    return md


def _render(md_text: str, gm_notes: bool) -> str:
    md_text = _replace_map_shortcodes(md_text)
    md_text = _replace_page_mentions(md_text)

    html = _converter(gm_notes).convert(md_text)
    html = lazy_image_html(html)
    html = lazy_link_html(html)

    cleaned = bleach.clean(
        html,
        tags=_ALLOWED_TAGS.union({"a"}),
        attributes=_ALLOWED_ATTRS,
        strip=True,
    )
    return bleach.linkify(cleaned)


RENDER_TTL = 86400


def render_markdown(md_text: str, *, gm_notes: bool = False, cache: bool = True) -> str:
    """HTML of a Markdown text. GM notes are left out unless ``gm_notes`` says the reader may
    see them (see ``accounts.roles.can_see_gm_notes``).

    The result is kept: the same text gives the same HTML until a page or a map appears,
    disappears or moves (``core.versions.links``), or the language changes. ``cache=False``
    for texts that are rendered only once (the live preview of the editor).
    """
    md_text = md_text or ""
    if not cache or len(md_text) < 40:  # nothing to gain on a few words
        return _render(md_text, gm_notes)
    digest = hashlib.blake2b(md_text.encode(), digest_size=16).hexdigest()
    maps = int(
        is_enabled(MAPS)
    )  # the setting can change with the environment, not only a save
    key = f"md:{versions.links.get()}:{render_key()}:{maps}:{int(gm_notes)}:{digest}"
    html = django_cache.get(key)
    if html is None:
        html = _render(md_text, gm_notes)
        django_cache.set(key, html, RENDER_TTL)
    return html
