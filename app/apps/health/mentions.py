"""Unlinked mentions: titles of pages written as plain text, where a [[link]] could be.

A name is the title of a page (in the main language) or a former address of it. It is looked for
as whole words, ignoring case and accents, in the prose of a text: not in a link, in code, in a
heading or in a GM note (see ``core.utils.markdown.spans_in_prose``). A page the text already
links to is not reported: one link is enough.
"""

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from django.core.cache import cache

from core import versions
from core.utils.markdown import spans_in_prose
from health.models import IgnoredTitle
from pages import access, nav, search, wikilinks
from pages.models import Page, PageSlugAlias
from pages.utils import links_in

# Letters and digits a name must hold: shorter ones ("Or", "Est") are words of the language.
MIN_LENGTH = 4
CONTEXT = 40
CITING_LIMIT = 100
TTL = 86400

_WORD = re.compile(r"[^\W_]+")

# What is not prose and could be broken by putting a mark in it. Wider than needed is fine; what
# this lets through is checked by the converter.
_NOT_PROSE = re.compile(
    r"""
      <!--.*?-->
    | ^<(?:div|p|table|ul|ol|details|figure|blockquote|section|article|aside|h[1-6]|pre|dl|
          iframe|center)\b[^\n]*(?:\n(?![ \t]*\n)[^\n]*)*    # a block of HTML
    | ^[ \t>]*(?:!!!|\?\?\?\+?|:::|```|~~~)[^\n]*            # admonitions, notes and fences
    | ^[ ]{0,3}\*?\[[^\]\n]+\]:[^\n]*                        # definitions
    | !?\[(?:[^\[\]]|\[[^\[\]]*\])*\]                        # anything between brackets...
      (?:\((?:[^()\n]|\([^()\n]*\))*\)|\[[^\]\n]*\])?        # ... and where it leads
    | <[^<>\n]*>
    | \{[:\#.][^}\n]*\}                                      # attributes
    | !page:[^\n]*?:[\w-]+
    | !map:[\w-]+
    | &\#?\w+;
    | (?:https?://|www\.)[^\s<>]+
    | [^\s()<>]+@[^\s()<>]+\.\w+
    | [^\s()<>]+\.[a-z]{2,}(?:[/?\#][^\s<>]*)?(?![\w])       # an address without "http"
    """,
    re.VERBOSE | re.MULTILINE | re.DOTALL,
)


@lru_cache(maxsize=4096)
def _fold_char(char: str) -> str:
    base, *marks = unicodedata.normalize("NFD", char)
    if not all(unicodedata.combining(mark) for mark in marks):
        base = char
    lowered = base.lower()
    return lowered if len(lowered) == 1 else char


def fold(text: str) -> str:
    """Without case nor accents, and of the same length: positions stay those of the text."""
    return "".join(map(_fold_char, text))


def _separator(text: str) -> str:
    """What is between two words. A line break stays: a name does not go over two lines."""
    return re.sub(r"[^\S\n]+", " ", text.replace("’", "'"))


@dataclass(frozen=True)
class _Name:
    words: tuple[str, ...]
    separators: tuple[str, ...] | None  # None: a space or a hyphen (former addresses)
    before: str  # what the name holds before its first word and after its last one
    after: str
    pk: int
    title: str | None  # None for a former address

    def span(self, text: str, found: list, at: int) -> tuple[int, int] | None:
        """Where the name is in the folded ``text``, from the word ``at`` of ``found``."""
        words = found[at : at + len(self.words)]
        if len(words) < len(self.words):
            return None
        if any(word[0] != expected for word, expected in zip(words, self.words)):
            return None
        for index, (left, right) in enumerate(zip(words, words[1:])):
            separator = _separator(text[left[2] : right[1]])
            if self.separators is None:
                if separator not in (" ", "-"):
                    return None
            elif separator != self.separators[index]:
                return None
        start, end = words[0][1] - len(self.before), words[-1][2] + len(self.after)
        if start < 0 or _separator(text[start : words[0][1]]) != self.before:
            return None
        if _separator(text[words[-1][2] : end]) != self.after:
            return None
        # A compound is one word: "Mère" is not in "grand-mère".
        if start > 1 and text[start - 1] == "-" and text[start - 2].isalnum():
            return None
        if text[end : end + 1] == "-" and text[end + 1 : end + 2].isalnum():
            return None
        return start, end


def _name(written: str, pk: int, title: str | None) -> _Name | None:
    folded = fold(unicodedata.normalize("NFC", written).strip())
    found = list(_WORD.finditer(folded))
    if sum(len(word[0]) for word in found) < MIN_LENGTH:
        return None
    separators = None
    if title is not None:
        separators = tuple(
            _separator(folded[a.end() : b.start()]) for a, b in zip(found, found[1:])
        )
    return _Name(
        words=tuple(word[0] for word in found),
        separators=separators,
        before=_separator(folded[: found[0].start()]) if title is not None else "",
        after=_separator(folded[found[-1].end() :]) if title is not None else "",
        pk=pk,
        title=title,
    )


_index = (None, None)  # (structure it was built from, index) of this worker


def _names() -> dict[str, list[_Name]]:
    """The names to look for, by their first word, the longest first."""
    global _index
    structure = nav.structure()
    if _index[0] is not structure:
        names = [_name(title, pk, title) for pk, title in structure["title"].items()]
        names += [
            _name(slug.replace("-", " "), pk, None)
            for slug, pk in structure["aliases"].items()
        ]
        index: dict[str, list[_Name]] = {}
        for name in filter(None, names):
            index.setdefault(name.words[0], []).append(name)
        for found in index.values():
            # Titles before former addresses of the same length.
            found.sort(
                key=lambda n: (
                    -len(n.words),
                    -sum(map(len, n.words)),
                    n.title is None,
                    n.pk,
                )
            )
        _index = (structure, index)
    return _index[1]


@dataclass(frozen=True)
class Mention:
    page_id: int
    start: int
    end: int
    written: str  # the name as the text writes it
    replacement: str  # the link to write in its place
    line: int
    ch: int  # in UTF-16 units, as the editor counts them
    length: int
    before: str  # what surrounds it on its line
    after: str


def _utf16(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _replacement(written: str, pk: int, source_id: int | None, in_table: bool) -> str:
    """The [[link]] that keeps the text as it was written."""
    if not set("[]|#") & set(written) and wikilinks.resolve(written, source_id) == pk:
        return f"[[{written}]]"
    target = wikilinks.link_target(pk).split("|", 1)[0]
    separator = r"\|" if in_table else "|"  # or it would end the cell
    return f"[[{target}{separator}{written}]]"


def _candidates(text: str, source_id: int | None) -> list[tuple[int, int, int]]:
    """``(start, end, page)`` of the names met outside what is plainly not prose."""
    masked = _NOT_PROSE.sub(lambda m: re.sub(r"[^\n]", "\0", m[0]), text)
    folded = fold(masked)
    found = [(m[0], m.start(), m.end()) for m in _WORD.finditer(folded)]
    index = _names()
    candidates, at = [], 0
    while at < len(found):
        for name in index.get(found[at][0], ()):
            span = name.span(folded, found, at)
            if span is None:
                continue
            start, end = span
            pk = name.pk
            if name.title is not None:  # of two pages of a title, the closest
                pk = wikilinks.resolve(name.title, source_id) or pk
            if not (start and text[start - 1] in "!\\"):  # "![[" is not a link
                candidates.append((start, end, pk))
            at += len(name.words) - 1
            break
        at += 1
    return candidates


def unlinked_mentions(text: str, source_id: int | None = None) -> list[Mention]:
    """The mentions of a text, in its order. ``source_id``: the page the text belongs to."""
    text = text or ""
    candidates = _candidates(text, source_id)
    if not candidates:
        return []
    # Filtered once every name is read: an ignored "Port Royal" is not a mention of "Port".
    left_out = set(IgnoredTitle.objects.values_list("page_id", flat=True))
    left_out |= {pk for pk, *_rest in links_in(text, source_id)}
    left_out.add(source_id)
    candidates = [c for c in candidates if c[2] not in left_out]
    prose = spans_in_prose(text, [(start, end) for start, end, _pk in candidates])

    mentions = []
    for index, (start, end, pk) in enumerate(candidates):
        if index not in prose:
            continue
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        line_end = len(text) if line_end < 0 else line_end
        written = text[start:end]
        mentions.append(
            Mention(
                page_id=pk,
                start=start,
                end=end,
                written=written,
                replacement=_replacement(written, pk, source_id, prose[index]),
                line=text.count("\n", 0, start),
                ch=_utf16(text[line_start:start]),
                length=_utf16(written),
                before=text[max(line_start, start - CONTEXT) : start],
                after=text[end : min(line_end, end + CONTEXT)],
            )
        )
    return mentions


def count_for(page: Page, text: str) -> int:
    """How many pages ``text``, that of ``page``, names without linking to them (kept)."""
    digest = hashlib.blake2b(text.encode(), digest_size=16).hexdigest()
    key = (
        f"mentions:{access.version()}:{versions.ignored_titles.get()}:"
        f"{page.pk}:{digest}"
    )
    count = cache.get(key)
    if count is None:
        count = len({m.page_id for m in unlinked_mentions(text, page.pk)})
        cache.set(key, count, TTL)
    return count


def citing(page: Page, sessions=None) -> tuple[list[Page], list]:
    """The other way round: the pages, and those of ``sessions`` (a queryset), whose text names
    ``page`` without linking to it."""
    names = [_name(page.title, page.pk, page.title)] + [
        _name(slug.replace("-", " "), page.pk, None)
        for slug in PageSlugAlias.objects.filter(page=page).values_list(
            "slug", flat=True
        )
    ]
    phrases = [list(name.words) for name in names if name]
    if not phrases or IgnoredTitle.objects.filter(page=page).exists():
        return [], []
    first_words = {words[0] for words in phrases}

    def may_name_it(text):
        folded = fold(text)
        return any(word in folded for word in first_words)

    def names_it(text, source_id):
        return any(m.page_id == page.pk for m in unlinked_mentions(text, source_id))

    # The search index finds the pages it holds; the others are read one by one.
    indexed = search.find_phrases(phrases, CITING_LIMIT)
    others = [
        pk
        for pk, text in Page.objects.exclude(is_published=True, show_in_nav=True)
        .values_list("pk", "content_md")
        .iterator()
        if may_name_it(text)
    ]
    found = Page.objects.filter(pk__in=[*indexed, *others][:CITING_LIMIT]).exclude(
        pk=page.pk
    )
    pages = sorted(
        (other for other in found if names_it(other.content_md, other.pk)),
        key=lambda other: other.title.casefold(),
    )

    found_sessions = []
    if sessions is not None:
        read = 0
        for session in sessions.select_related("campaign").order_by("-date", "-id"):
            if not may_name_it(session.content_md):
                continue
            if names_it(session.content_md, None):
                found_sessions.append(session)
            read += 1
            if read == CITING_LIMIT:
                break
    return pages, found_sessions
