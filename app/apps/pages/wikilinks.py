"""``[[Title]]`` links between pages, written as in Obsidian and found by name.

``[[Title]]``, ``[[Title|shown text]]``, ``[[Title#Heading]]`` and ``[[#Heading]]``. A name is
matched, ignoring case, against the titles of the pages (in the main language), then their
addresses, then their former addresses. ``[[Folder/Title]]`` narrows the choice to the pages
under ``Folder``, and ``[[/Folder/Title]]`` to the one at that exact place. When several pages
answer, the closest in the tree to the page that holds the link wins, then the oldest.

Everything is read from the structure of the wiki kept in memory (``pages.nav``): a page full of
links costs no query of its own.
"""

import re
import unicodedata
from typing import NamedTuple

from django.utils.text import slugify

from pages import nav

# "![[file]]" embeds a file, and "\[[" is an escaped bracket: neither is a link.
WIKILINK_PATTERN = r"(?<![!\\])\[\[([^\[\]\n]+?)\]\]"
EMBED_PATTERN = r"!\[\[([^\[\]\n]+?)\]\]"

# In a Markdown table the separator is written "\|", or it would end the cell.
_LABEL_SEPARATOR = re.compile(r"\\?\|")
# What a title cannot hold and still be written between the brackets.
_UNWRITABLE = set("[]|#")


class Wikilink(NamedTuple):
    name: str  # empty for a link to a heading of the same page
    section: str
    label: str  # what was written after "|"

    @property
    def text(self) -> str:
        """What the reader sees."""
        if self.label:
            return self.label
        return " > ".join(part for part in (self.name, self.section) if part)


def parse(inner: str) -> Wikilink:
    """What is written between the brackets."""
    target, *label = _LABEL_SEPARATOR.split(inner, maxsplit=1)
    name, _, section = target.partition("#")
    # "A#B#C" goes to the heading C; "#^block" names a block, which has no address here.
    section = section.rsplit("#", 1)[-1].strip()
    if section.startswith("^"):
        section = ""
    return Wikilink(name.strip(), section, label[0].strip() if label else "")


def _key(name: str) -> str:
    return unicodedata.normalize("NFC", " ".join(name.split())).casefold()


_index = (None, None)  # (structure it was built from, index) of this worker


def _lookup() -> tuple[dict, dict]:
    """The structure of the wiki, and its pages by title, address and former address."""
    global _index
    structure = nav.structure()
    if _index[0] is not structure:
        index = {"title": {}, "slug": {}, "alias": {}}
        for pk, title in structure["title"].items():
            index["title"].setdefault(_key(title), []).append(pk)
        for pk, slug in structure["slug"].items():
            index["slug"].setdefault(_key(slug), []).append(pk)
        for slug, pk in structure["aliases"].items():
            index["alias"].setdefault(_key(slug), []).append(pk)
        _index = (structure, index)
    return structure, _index[1]


def _matches(index: dict, name: str):
    """The pages answering to ``name``, from the best kind of answer to the worst."""
    yield index["title"].get(_key(name), [])
    if "/" in name:  # a path, not an address
        return
    yield index["slug"].get(_key(name), [])
    if slug := slugify(name):
        yield index["slug"].get(slug, [])
        yield index["alias"].get(slug, [])


def _chain(structure: dict, pk: int) -> list[int]:
    """The page and its ancestors, from the root."""
    chain = []
    while pk is not None:
        chain.append(pk)
        pk = structure["parent"][pk]
    return chain[::-1]


def _closest(structure: dict, candidates: list[int], source_id: int | None) -> int:
    if len(candidates) == 1 or source_id not in structure["parent"]:
        return min(candidates)
    here = _chain(structure, source_id)

    def distance(pk):
        there = _chain(structure, pk)
        shared = 0
        for a, b in zip(here, there):
            if a != b:
                break
            shared += 1
        return (-shared, abs(len(there) - len(here)), pk)

    return min(candidates, key=distance)


def _is_under(structure: dict, pk: int, folders: list[str], anchored: bool) -> bool:
    for folder in reversed(folders):
        pk = structure["parent"][pk]
        if pk is None or _key(folder) not in (
            _key(structure["title"][pk]),
            _key(structure["slug"][pk]),
        ):
            return False
    return not anchored or structure["parent"][pk] is None


def resolve(name: str, source_id: int | None = None) -> int | None:
    """The id of the page ``name`` designates, seen from the page ``source_id``."""
    structure, index = _lookup()
    name = name.strip()
    for candidates in _matches(index, name):
        if candidates:
            return _closest(structure, candidates, source_id)

    if "/" not in name:
        return None
    segments = [part.strip() for part in name.split("/") if part.strip()]
    if not segments:
        return None
    *folders, leaf = segments
    for candidates in _matches(index, leaf):
        found = [
            pk
            for pk in candidates
            if _is_under(structure, pk, folders, anchored=name.startswith("/"))
        ]
        if found:
            return _closest(structure, found, source_id)
    return None


def by_slug(slug: str) -> int | None:
    """The page an address (current or former) leads to, the oldest if it is used twice."""
    structure, index = _lookup()
    found = [pk for pk in index["slug"].get(_key(slug), [])] or index["alias"].get(
        _key(slug), []
    )
    return min(found) if found else None


def slug_of(pk: int) -> str:
    return nav.structure()["slug"][pk]


def slug_for_missing(name: str) -> str:
    """The address the page of a link that leads nowhere would get."""
    return slugify(name.rstrip("/").rsplit("/", 1)[-1])


def link_target(pk: int) -> str:
    """What to write between the brackets to link to this page: its title, or else its path."""
    structure, index = _lookup()
    title = structure["title"][pk]
    if len(index["title"][_key(title)]) == 1 and not _UNWRITABLE & set(title):
        return title
    label = title.replace("[", "(").replace("]", ")")
    return f"/{nav.path_of(pk)}|{label}"
