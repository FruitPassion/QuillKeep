import hashlib
import re
import threading
import xml.etree.ElementTree as etree
from html import escape
from html.parser import HTMLParser

import nh3
from django.core.cache import cache as django_cache
from django.utils.translation import gettext
from markdown import Markdown
from markdown.blockprocessors import BlockProcessor
from markdown.extensions import Extension
from markdown.extensions.admonition import AdmonitionExtension, AdmonitionProcessor
from markdown.extensions.toc import slugify as heading_id
from markdown.inlinepatterns import InlineProcessor
from markdown.treeprocessors import Treeprocessor
from markdown.util import STX, AtomicString

from core import versions
from core.certainty import CERTAINTY_CHOICES, MARKED_LEVELS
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
    r"(?:^|\n)[ ]{0,3}:::[ \t]*(?P<kind>gm|pov)(?![\w-])[ \t]*(?P<title>[^\n]*?)[ \t]*(?:\n|$)",
    re.IGNORECASE,
)
_FENCE_CLOSING = re.compile(r"[ ]{0,3}:::[ \t]*$")
# Any ``:::word`` line opens a block, whatever its kind: a block inside another has its own closing
# line, and that one must not end the block around it.
_FENCE_ANY_OPENING = re.compile(r"[ ]{0,3}:::[ \t]*[\w-]")
# The text-level cleaning is looser than the parser (any indentation, blockquote marks): it may
# take out too much, never too little. See ``strip_gm_notes``.
_LOOSE_OPENING = re.compile(r"[ \t]*:::[ \t]*gm(?![\w-])", re.IGNORECASE)
_LOOSE_POV_OPENING = re.compile(
    r"[ \t]*:::[ \t]*pov(?![\w-])[ \t]*(?P<title>.*)", re.IGNORECASE
)
_LOOSE_ANY_OPENING = re.compile(r"[ \t]*:::[ \t]*[\w-]")
_LOOSE_CLOSING = re.compile(r"[ \t]*:::[ \t]*$")


def _read_fence_body(chunk: str, blocks: list[str]) -> tuple[list[str], str]:
    """The body of a ``:::`` block that was just opened, and the text after its closing line.

    ``chunk`` is what follows the opening line in its block; ``blocks`` are the blocks after it (the
    parser cut the text at blank lines, the note goes on over them). A line that opens another
    block counts: the closing line of that one does not end this one. Never closed: the body runs
    to the end of the text.
    """
    depth, body = 1, []
    while True:
        pos = 0
        for line in chunk.split("\n"):
            if _FENCE_CLOSING.match(line):
                depth -= 1
                if depth == 0:
                    body.append(chunk[:pos])
                    return body, chunk[pos + len(line) + 1 :]
            elif _FENCE_ANY_OPENING.match(line):
                depth += 1
            pos += len(line) + 1
        body.append(chunk)
        if not blocks:
            return body, ""
        chunk = blocks.pop(0)


def _unquoted(title: str) -> str:
    title = title.strip()
    if len(title) >= 2 and title[0] == title[-1] and title[0] in "\"'":
        title = title[1:-1].strip()
    return title


def _read_pov_heading(text: str) -> tuple[str, str, bool]:
    """The narrator, the certainty and "for game masters only" of ``:::pov Narrator | rumour, gm``.

    What follows the last ``|`` is a list of options only if every word of it is one: otherwise it
    is part of the narrator (``[[The Empire|the Empire]]`` is a link, not a certainty).
    """
    title = text.strip()
    head, bar, tail = title.rpartition("|")
    words = [word.lower() for word in re.split(r"[,\s]+", tail.strip()) if word]
    if bar and words and all(word in _POV_OPTIONS for word in words):
        title = head.strip()
    else:
        words = []
    level = next((word for word in words if word in MARKED_LEVELS), "")
    return _unquoted(title), level, GM_CLASS in words


_POV_OPTIONS = {GM_CLASS, *MARKED_LEVELS}
POV_CLASS = "pov"


def _is_pov(element) -> bool:
    return element.tag == "div" and POV_CLASS in element.get("class", "").split()


class _GMFenceProcessor(BlockProcessor):
    """``:::gm Title`` ... ``:::``, a note bounded by its two lines; and ``:::pov Narrator``
    ... ``:::``, the same passage as one narrator tells it."""

    def test(self, parent, block):
        return bool(_FENCE_OPENING.search(block))

    def run(self, parent, blocks):
        block = blocks.pop(0)
        opening = _FENCE_OPENING.search(block)
        before = block[: opening.start()]
        if before.strip():
            self.parser.parseBlocks(parent, [before])

        body, after = _read_fence_body(block[opening.end() :], blocks)

        note = etree.SubElement(parent, "div")
        heading = etree.SubElement(note, "p")
        if opening["kind"].lower() == POV_CLASS:
            title, level, gm_only = _read_pov_heading(opening["title"])
            # Only for game masters: the same class as a note, so that whoever may not read it
            # never receives it (see ``_GMNotesRemover``).
            note.set("class", f"{POV_CLASS} {GM_CLASS}" if gm_only else POV_CLASS)
            heading.set("class", "pov-title")
            heading.text = title or gettext("Neutral version")
            if level:
                heading.set("data-pov-certainty", str(dict(CERTAINTY_CHOICES)[level]))
        else:
            # Not yet "admonition": the admonition processor would take the indented block that
            # follows for the rest of this note. The labeler below gives it that class.
            note.set("class", GM_CLASS)
            heading.set("class", "admonition-title")
            heading.text = _unquoted(opening["title"]) or gettext("GM note")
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
            node.set("class", "pov gm" if _is_pov(node) else "admonition gm")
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


class _PovGrouper(Treeprocessor):
    """Versions that follow each other are the tabs of one group, where they are written."""

    def run(self, root):
        def group(parent):
            children = list(parent)
            run = []
            for child in [*children, None]:
                if child is not None and _is_pov(child):
                    run.append(child)
                    continue
                if run:
                    wrapper = etree.Element("div")
                    wrapper.set("class", "pov-group")
                    parent.insert(list(parent).index(run[0]), wrapper)
                    for version in run:
                        parent.remove(version)
                        wrapper.append(version)
                        group(version)
                    run = []
                if child is not None:
                    group(child)

        group(root)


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
        # After the removal: the versions around a removed one are neighbours.
        md.treeprocessors.register(_PovGrouper(md), "pov_grouper", 24)


# ------------------------------------------------------------------ [[links]]
#
# Inline patterns, so that what is written in code stays as it is, and so that the links of a
# removed GM note are never looked at. See ``pages.wikilinks`` for the syntax.


def _page_attributes(url: str | None, page_id: int | None = None) -> dict[str, str]:
    """The attributes of a link to a page; no address: the page does not exist."""
    if url is None:
        return {"href": "#", "class": "wikilink--missing"}
    attributes = {"href": url, "class": "wikilink"}
    if page_id is not None:  # what the preview on hover asks for
        attributes["data-page-id"] = str(page_id)
    return attributes


class _WikilinkProcessor(InlineProcessor):
    def handleMatch(self, m, data):
        from pages import nav, wikilinks

        # (STX: a piece of code was already set aside inside the brackets.)
        if STX in m.group(1):
            return None, None, None
        link = wikilinks.parse(m.group(1))
        if not link.name and not link.section:
            return None, None, None
        self.md.wikilinks.append(link)

        anchor = heading_id(link.section, "-")
        anchor = f"#{anchor}" if anchor else ""
        if not link.name:  # a heading of the page being read
            attributes = _page_attributes(anchor or "#")
        else:
            pk = wikilinks.resolve(link.name, self.md.wikilink_source)
            url = None if pk is None else nav.page_url(nav.path_of(pk)) + anchor
            attributes = _page_attributes(url, pk)

        element = etree.Element("a", attributes)
        element.text = AtomicString(link.text)
        return element, m.start(0), m.end(0)


class _EmbedProcessor(InlineProcessor):
    """``![[file]]`` is not a link. Files cannot be found by name yet: said, not guessed."""

    def handleMatch(self, m, data):
        if STX in m.group(1):
            return None, None, None
        name = m.group(1).split("|")[0].rstrip("\\").strip()
        element = etree.Element("span", {"class": "image-missing"})
        element.text = AtomicString(f"[{name}]")
        return element, m.start(0), m.end(0)


# ------------------------------------------------------------ !page: and !map:
#
# Patterns of the converter too: written in code, they stay as they are.

# The slug stops at the first character a slug cannot hold: "see !page:The keep:the-keep." works.
PAGE_MENTION_PATTERN = rf"!page:([^:\n{STX}]+):([\w-]+)"
MAP_RE = re.compile(r"!map:([a-zA-Z0-9_-]{1,100})")
# A map alone on its line. (Four spaces or more would make it code.)
_MAP_LINE = re.compile(rf"^[ ]{{0,3}}{MAP_RE.pattern}[ \t]*$", re.MULTILINE)


class _PageMentionProcessor(InlineProcessor):
    """``!page:Label:slug``, the older way to link to a page."""

    def handleMatch(self, m, data):
        from pages import nav, wikilinks

        label, slug = m.group(1).strip(), m.group(2)
        self.md.mentions.append((label, slug))
        pk = wikilinks.by_slug(slug)
        url = None if pk is None else nav.page_url(nav.path_of(pk))
        element = etree.Element("a", _page_attributes(url, pk))
        element.text = label  # not atomic: "*emphasis*" in it still counts
        return element, m.start(0), m.end(0)


def _maps_named_in(md_text: str) -> dict:
    """The maps a text may embed, by their slug: one query, whatever their number."""
    from maps.models import Map

    slugs = set(MAP_RE.findall(md_text))
    # With the maps module off, no table is read and no map is embedded (so no Leaflet is loaded).
    if not slugs or not is_enabled(MAPS):
        return {}
    return {m.slug: m for m in Map.objects.filter(slug__in=slugs)}


def _map_html(md: Markdown, slug: str) -> str:
    """The place of a map in the page, set aside until the text has been converted."""
    mp = md.maps.get(slug)
    if mp is None:
        label = gettext("Map not found: %(slug)s") % {"slug": slug}
        return md.htmlStash.store(f'<span class="map-missing">[{label}]</span>')
    # Shown by the script of the page if the map cannot be loaded (it has no catalogue of its own).
    error = escape(gettext("The map could not be loaded."), quote=True)
    return md.htmlStash.store(
        f'<div class="map-embed" '
        f'data-map="{mp.slug}" '
        f'data-map-id="{mp.id}" '
        f'data-error="{error}">'
        f"<!-- Map: {mp.title} -->"
        f"</div>"
    )


class _MapLineProcessor(BlockProcessor):
    """A map on its own line is a block of its own, not a part of the paragraph around it."""

    def test(self, parent, block):
        return bool(_MAP_LINE.search(block))

    def run(self, parent, blocks):
        block = blocks.pop(0)
        line = _MAP_LINE.search(block)
        before = block[: line.start()].rstrip("\n")
        if before.strip():
            self.parser.parseBlocks(parent, [before])
        etree.SubElement(parent, "p").text = _map_html(self.parser.md, line[1])
        if after := block[line.end() :].lstrip("\n"):
            blocks.insert(0, after)


class _MapProcessor(InlineProcessor):
    def handleMatch(self, m, data):
        return _map_html(self.md, m.group(1)), m.start(0), m.end(0)


# ---------------------------------------------------------------- bare addresses
#
# "https://example.org" and "www.example.org" written in a text become links; "readme.md" or
# "node.js" do not (a dotted name is not an address). Written in code, they stay as they are.
_BARE_ADDRESS = rf"(?<![\w/@.=\"'>-])((?i:https?://|www\.)[^\s<>\"{STX}\x03]+)"
# What ends a sentence rather than an address, and the brackets it does not close.
_ADDRESS_END = ".,;:!?*_~'"
_ADDRESS_BRACKETS = {")": "(", "]": "["}


def _end_of_address(address: str) -> str:
    while address:
        last = address[-1]
        opening = _ADDRESS_BRACKETS.get(last)
        if last in _ADDRESS_END or (
            opening and address.count(last) > address.count(opening)
        ):
            address = address[:-1]
        else:
            break
    return address


class _AutolinkProcessor(InlineProcessor):
    ANCESTOR_EXCLUDES = ("a",)

    def handleMatch(self, m, data):
        # (A link written in HTML: its text is not one more link.)
        before = data[: m.start(0)]
        if before.rfind("<a ") > before.rfind("</a>"):
            return None, None, None
        address = _end_of_address(m.group(1))
        host = address.split("://", 1)[-1]
        if host.lower().startswith("www."):
            host = host[4:]
        if not host or host[0] in "/?#:":
            return None, None, None
        element = etree.Element(
            "a", {"href": address if "://" in address else f"https://{address}"}
        )
        element.text = AtomicString(address)
        return element, m.start(0), m.start(0) + len(address)


class _AutolinkExtension(Extension):
    def extendMarkdown(self, md):
        # After the links, the images and <https://...> (120), before the raw HTML and the emphasis.
        md.inlinePatterns.register(
            _AutolinkProcessor(_BARE_ADDRESS, md), "bare_address", 115
        )


class _ShortcodeExtension(Extension):
    def extendMarkdown(self, md):
        self.md = md
        md.registerExtension(self)
        # After every other kind of block, before the paragraph (10).
        md.parser.blockprocessors.register(_MapLineProcessor(md.parser), "map_line", 12)
        md.inlinePatterns.register(
            _PageMentionProcessor(PAGE_MENTION_PATTERN, md), "page_mention", 184
        )
        md.inlinePatterns.register(_MapProcessor(MAP_RE.pattern, md), "map_embed", 183)
        self.reset()

    def reset(self):
        self.md.mentions = []  # the "!page:" met in the text, as (label, slug)
        self.md.maps = {}  # the maps it may embed (see ``_maps_named_in``)


class _WikilinkExtension(Extension):
    def extendMarkdown(self, md):
        from pages import wikilinks

        self.md = md
        md.registerExtension(self)
        # After the code spans (190), before the escapes (180), the links and the images.
        md.inlinePatterns.register(
            _EmbedProcessor(wikilinks.EMBED_PATTERN, md), "wiki_embed", 186
        )
        md.inlinePatterns.register(
            _WikilinkProcessor(wikilinks.WIKILINK_PATTERN, md), "wikilink", 185
        )
        self.reset()

    def reset(self):
        self.md.wikilinks = []  # the links met in the text
        self.md.wikilink_source = None  # the id of the page the text belongs to


def _extensions(gm_notes: bool):
    return [
        *_MD_EXTENSIONS,
        _GMAdmonitionExtension(gm_notes),
        _WikilinkExtension(),
        _ShortcodeExtension(),
        _AutolinkExtension(),
    ]


_GM_OPENING = re.compile(
    r"^(?P<prefix>(?:[ \t]*>)*)(?P<indent>[ \t]*)!!! ?"
    r"(?P<classes>[\w\-]+(?: +[\w\-]+)*)(?: +\".*?\")? *$",
    re.IGNORECASE,
)
_QUOTE_PREFIX = re.compile(r"^(?:[ \t]*>)*")


def _without_quote_marks(line: str) -> str:
    return line[_QUOTE_PREFIX.match(line).end() :]


def _body_indent(line: str) -> int | None:
    """Indentation of a line after its blockquote marks; None for a blank line."""
    text = line[_QUOTE_PREFIX.match(line).end() :].expandtabs(4)
    if not text.strip():
        return None
    return len(text) - len(text.lstrip())


def _lines_of(md_text: str) -> list[str]:
    # A browser sends CRLF; the parser reads it as LF, and so must the cleaning of the text.
    return (md_text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _opens_gm_only_block(line: str) -> bool:
    """Whether a line opens a ``:::`` block that only game masters receive: a note, or a version
    of a passage that is marked ``gm``."""
    text = _without_quote_marks(line)
    if _LOOSE_OPENING.match(text):
        return True
    pov = _LOOSE_POV_OPENING.match(text)
    return bool(pov) and _read_pov_heading(pov["title"])[2]


def _end_of_block(lines: list[str], start: int) -> tuple[int, bool]:
    """Where the ``:::`` block opened on ``lines[start]`` ends: the index of the line after its
    closing line (the end of the text if there is none), and whether it was closed.

    The indentation of each block still open is kept: a closing line indented far more than its
    block is no closing line for the parser, so it is not one here either.
    """
    open_blocks = [_body_indent(lines[start])]
    i = start + 1
    while i < len(lines):
        text = _without_quote_marks(lines[i])
        if _LOOSE_ANY_OPENING.match(text):
            open_blocks.append(_body_indent(lines[i]))
        elif _LOOSE_CLOSING.match(text) and (
            _body_indent(lines[i]) <= open_blocks[-1] + 3
        ):
            open_blocks.pop()
            if not open_blocks:
                return i + 1, True
        i += 1
    return i, False


def common_text(md_text: str) -> str:
    """What every reader gets whichever version they pick: the text without its ``:::pov``
    blocks. A text that is only versions gives the body of the first one instead (a preview needs
    some words).
    """
    lines = _lines_of(md_text)
    kept, first, i = [], None, 0
    while i < len(lines):
        if _LOOSE_POV_OPENING.match(_without_quote_marks(lines[i])):
            end, closed = _end_of_block(lines, i)
            if first is None:
                first = lines[i + 1 : end - 1 if closed else end]
            i = end
            continue
        kept.append(lines[i])
        i += 1
    text = "\n".join(kept)
    return text if text.strip() or first is None else "\n".join(first)


def strip_gm_notes(md_text: str) -> str:
    """The Markdown source without its GM notes, for what is not rendered (thumbnails, links).

    Best effort on the text; what a reader sees is decided by ``render_markdown``.
    """
    lines = _lines_of(md_text)
    kept, i = [], 0
    while i < len(lines):
        if _opens_gm_only_block(lines[i]):
            i = _end_of_block(lines, i)[0]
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


_ALLOWED_TAGS = frozenset(
    {
        "a",
        "abbr",
        "acronym",
        "b",
        "blockquote",
        "code",
        "details",
        "div",
        "em",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "img",
        "li",
        "ol",
        "p",
        "pre",
        "span",
        "strong",
        "summary",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "ul",
    }
)

# What a tag may carry. Nothing else passes: no ``style``, no ``on*``, no unknown ``data-*``.
_ALLOWED_ATTRS = {
    "abbr": {"title"},
    "acronym": {"title"},
    # What "[[Page#Heading]]" and the table of contents point to.
    **{f"h{level}": {"id"} for level in range(1, 7)},
    # The class is checked by ``_attribute_filter``.
    "span": {"class"},
    "img": {"src", "alt", "title", "class", "width", "height", "loading", "decoding"},
    "a": {"href", "title", "target", "rel", "class", "data-page-id"},
    "p": {"data-gm-label", "data-pov-certainty"},
    "i": {"class", "aria-hidden"},
    "div": {"id", "class"}
    | {f"data-{k}" for k in ["map", "lat", "lng", "zoom", "geojson", "error"]},
}
# A link may lead to a page of the wiki, to the web or to a mail address; not to a script.
_URL_SCHEMES = {"http", "https", "mailto"}
# The only classes of a <span>: the marks of a link or an image that points nowhere.
_MISSING_MARKS = {"map-missing", "image-missing"}


def _attribute_filter(tag: str, name: str, value: str) -> str | None:
    if tag == "span" and name == "class" and value not in _MISSING_MARKS:
        return None
    return value


def lazy_image_html(html_text: str) -> str:
    return re.sub(
        r'<img ([^>]*?)src="([^"]+)"([^>]*?)>',
        r'<img \1src="\2" loading="lazy"\3>',
        html_text,
    )


def lazy_link_html(html_text: str) -> str:
    """Opens the external links in a new tab and tells the search engines not to follow them.
    Links to pages (found or not) and to a heading of the same page are left alone."""
    pattern = (
        r'<a(?![^>]*\bclass="[^"]*\bwikilink\b[^"]*")'
        r'([^>]*?)href="(?!#)([^"]+)"([^>]*?)>'
    )
    replacement = (
        r'<a\1href="\2" class="external-link" target="_blank" '
        r'rel="noopener noreferrer nofollow"\3>'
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


def links_written_in(md_text: str) -> tuple[list, list]:
    """The ``!page:`` mentions, as (label, slug), and the ``[[links]]`` of a text, as a reader
    without GM rights meets them: not those written in a GM note or in code."""
    md_text = md_text or ""
    if "[[" not in md_text and "!page:" not in md_text:
        return [], []
    md = _converter(gm_notes=False)
    md.convert(md_text)
    return md.mentions, md.wikilinks


# Characters of the private use planes, put around a span to find it again in the HTML.
_OPENING_MARK, _CLOSING_MARK = 0xF0000, 0x100000
MAX_MARKED_SPANS = 0xFFFD
# Where a [[link]] cannot be written, or would not be read as one.
_NOT_PROSE = {"a", "code", "pre", "h1", "h2", "h3", "h4", "h5", "h6"}


class _MarkFinder(HTMLParser):
    """The marks met in the text of the prose (not in attributes, comments, code or links)."""

    def __init__(self):
        super().__init__()
        self.excluded = self.cells = 0
        self.opened: dict[int, bool] = {}  # index -> is it in a table
        self.closed: set[int] = set()

    def handle_starttag(self, tag, attrs):
        self.excluded += tag in _NOT_PROSE
        self.cells += tag in ("td", "th")

    def handle_endtag(self, tag):
        self.excluded -= tag in _NOT_PROSE
        self.cells -= tag in ("td", "th")

    def handle_data(self, data):
        if self.excluded:
            return
        for char in data:
            code = ord(char)
            if _OPENING_MARK <= code < _OPENING_MARK + MAX_MARKED_SPANS:
                self.opened[code - _OPENING_MARK] = self.cells > 0
            elif _CLOSING_MARK <= code < _CLOSING_MARK + MAX_MARKED_SPANS:
                self.closed.add(code - _CLOSING_MARK)


def spans_in_prose(md_text: str, spans: list[tuple[int, int]]) -> dict[int, bool]:
    """Which of the ``spans`` (ordered, not overlapping) of a text are prose for a reader without
    GM rights: ``{index of the span: is it in a table}``.

    Out: what is in a GM note, in code, in a link or in a heading. Said by the converter itself,
    so that it cannot disagree with what is shown.
    """
    spans = spans[:MAX_MARKED_SPANS]
    if not spans:
        return {}
    parts, last = [], 0
    for index, (start, end) in enumerate(spans):
        parts += [
            md_text[last:start],
            chr(_OPENING_MARK + index),
            md_text[start:end],
            chr(_CLOSING_MARK + index),
        ]
        last = end
    parts.append(md_text[last:])
    finder = _MarkFinder()
    finder.feed(_converter(gm_notes=False).convert("".join(parts)))
    finder.close()
    return {i: cell for i, cell in finder.opened.items() if i in finder.closed}


def _render(md_text: str, gm_notes: bool, source: int | None = None) -> str:
    converter = _converter(gm_notes)
    converter.wikilink_source = source
    converter.maps = _maps_named_in(md_text)
    html = converter.convert(md_text)
    html = lazy_image_html(html)
    html = lazy_link_html(html)

    return nh3.clean(
        html,
        tags=_ALLOWED_TAGS,
        clean_content_tags={"script", "style"},
        attributes=_ALLOWED_ATTRS,
        attribute_filter=_attribute_filter,
        strip_comments=True,
        link_rel=None,  # ``rel`` is allowed above, set by ``lazy_link_html``
        url_schemes=_URL_SCHEMES,
    )


RENDER_TTL = 86400
# Part of the key of a kept result. Bump it when the HTML of a text changes without the text
# changing (another sanitiser, a new rule): the old results are then never served again.
RENDER_VERSION = "md3"


def render_markdown(
    md_text: str,
    *,
    gm_notes: bool = False,
    cache: bool = True,
    source: int | None = None,
) -> str:
    """HTML of a Markdown text. GM notes are left out unless ``gm_notes`` says the reader may
    see them (see ``accounts.roles.can_see_gm_notes``).

    ``source`` is the id of the page the text belongs to: between two pages of the same name, a
    ``[[link]]`` goes to the closest one.

    The result is kept: the same text gives the same HTML until a page or a map appears,
    disappears or moves (``core.versions.links``), or the language changes. ``cache=False``
    for texts that are rendered only once (the live preview of the editor).
    """
    md_text = md_text or ""
    if not cache or len(md_text) < 40:  # nothing to gain on a few words
        return _render(md_text, gm_notes, source)
    digest = hashlib.blake2b(md_text.encode(), digest_size=16).hexdigest()
    maps = int(
        is_enabled(MAPS)
    )  # the setting can change with the environment, not only a save
    key = (
        f"{RENDER_VERSION}:{versions.links.get()}:{render_key()}:{maps}:{int(gm_notes)}:"
        f"{source or ''}:{digest}"
    )
    html = django_cache.get(key)
    if html is None:
        html = _render(md_text, gm_notes, source)
        django_cache.set(key, html, RENDER_TTL)
    return html
