"""Full-text search of the pages, on a SQLite FTS5 table kept in the instance database.

The index lives in the same file (and the same transaction) as the pages: nothing to back up
apart from the database, nothing to keep in sync by hand. A row is a page in a language
(``page_id``, ``lang``): one language without the multilingual module, one per language with it
(the translation of the title and of the text where there is one, the main text otherwise, so that
a search in any language finds every page).

What is indexed is what a reader without GM rights could read (``plain_text`` drops the GM notes
and the markup), for the pages that are published and shown in the navigation.
"""

import re

from django.conf import settings
from django.db import connection
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.translation import get_language

TABLE = "pages_search"

# Accents are ignored ("epee" finds "épée"); the prefix indexes make "drag" find "dragon" quickly.
CREATE_SQL = (
    f"CREATE VIRTUAL TABLE {TABLE} USING fts5("
    "title, body, page_id UNINDEXED, lang UNINDEXED, "
    "tokenize='unicode61 remove_diacritics 2', prefix='2 3 4')"
)
DROP_SQL = f"DROP TABLE IF EXISTS {TABLE}"

# The title weighs more than the body.
TITLE_WEIGHT, BODY_WEIGHT = 2.0, 1.0

# Markers around the matches of a snippet: control characters, so that they cannot be in the text.
_OPEN, _CLOSE = "\x02", "\x03"
_WORD = re.compile(r"\w+")


def is_indexable(page) -> bool:
    return bool(page.is_published and page.show_in_nav)


def indexable_pages():
    from pages.models import Page

    return Page.objects.filter(is_published=True, show_in_nav=True)


def indexed_languages() -> list[str]:
    """The languages of the index, the main one first."""
    from setup.services import get_instance_settings

    config = get_instance_settings()
    if not config.multilingual_enabled:
        return [config.default_language]
    others = [
        code for code, _name in settings.LANGUAGES if code != config.default_language
    ]
    return [config.default_language, *others]


def _translations(page_ids=None) -> dict:
    """``{page id: {language: texts}}`` of the pages (all of them when ``page_ids`` is None)."""
    from django.contrib.contenttypes.models import ContentType

    from multilingual.models import Translation
    from pages.models import Page

    rows = Translation.objects.filter(
        content_type=ContentType.objects.get_for_model(Page)
    )
    if page_ids is not None:
        rows = rows.filter(object_id__in=page_ids)
    found: dict = {}
    for page_id, language, data in rows.values_list("object_id", "language", "data"):
        found.setdefault(page_id, {})[language] = data
    return found


def _rows(page, languages, translations) -> list[tuple[int, str, str, str]]:
    """``(page id, language, title, body)`` of a page, for each language of the index."""
    from core.utils.markdown import plain_text

    main = plain_text(page.content_md)
    rows = []
    for index, language in enumerate(languages):
        texts = (
            {} if index == 0 else translations.get(language, {})
        )  # the main one first
        body = plain_text(texts["content_md"]) if texts.get("content_md") else main
        rows.append((page.pk, language, texts.get("title") or page.title, body))
    return rows


def _insert(cursor, rows) -> None:
    cursor.executemany(
        f"INSERT INTO {TABLE}(page_id, lang, title, body) VALUES (%s, %s, %s, %s)", rows
    )


def index_page(page) -> None:
    """(Re)index a page, or drop it from the index when it should not be there."""
    remove_page(page.pk)
    if is_indexable(page):
        languages = indexed_languages()
        translations = _translations([page.pk]).get(page.pk, {})
        with connection.cursor() as cursor:
            _insert(cursor, _rows(page, languages, translations))


def remove_page(pk) -> None:
    with connection.cursor() as cursor:
        cursor.execute(f"DELETE FROM {TABLE} WHERE page_id = %s", [pk])


def rebuild() -> int:
    """Empty the index and fill it again from the pages; returns the number of pages indexed."""
    languages = indexed_languages()
    translations = _translations()
    rows, total = [], 0
    for page in indexable_pages().iterator():
        rows.extend(_rows(page, languages, translations.get(page.pk, {})))
        total += 1
    with connection.cursor() as cursor:
        cursor.execute(f"DELETE FROM {TABLE}")
        _insert(cursor, rows)
    return total


def count() -> int:
    """Rows of the index: one per page and language."""
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT count(*) FROM {TABLE}")
        return cursor.fetchone()[0]


def _language() -> str:
    """The language to search in: the one in use, else the main one."""
    languages = indexed_languages()
    code = get_language() or ""
    return code if code in languages else languages[0]


def match_expression(query: str) -> str:
    """An FTS5 expression from what the visitor typed: every word, as a prefix.

    Each word is quoted, so the syntax of FTS5 (quotes, ``-``, ``AND``, ``NEAR``, ``:``...) can
    neither fail nor change what is searched. Empty when there is no word at all.
    """
    return " ".join(f'"{word}"*' for word in _WORD.findall(query or ""))


def _highlight(snippet: str):
    return mark_safe(
        escape(snippet).replace(_OPEN, "<mark>").replace(_CLOSE, "</mark>")
    )


def find(query: str, limit: int = 200) -> list[int]:
    """The ids of the pages containing all the words, best match first (no excerpt: cheap)."""
    expression = match_expression(query)
    if not expression:
        return []
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT page_id FROM {TABLE} WHERE {TABLE} MATCH %s AND lang = %s "
            f"ORDER BY bm25({TABLE}, %s, %s) LIMIT %s",
            [expression, _language(), TITLE_WEIGHT, BODY_WEIGHT, limit],
        )
        return [pk for (pk,) in cursor.fetchall()]


def find_phrases(phrases: list[list[str]], limit: int = 200) -> list[int]:
    """The ids of the pages whose text, in the main language, holds one of the phrases (each a
    list of words), best match first."""
    expression = " OR ".join(f'"{" ".join(words)}"' for words in phrases if words)
    if not expression:
        return []
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT page_id FROM {TABLE} WHERE {TABLE} MATCH %s AND lang = %s "
            "ORDER BY rank LIMIT %s",
            [f"body : ({expression})", indexed_languages()[0], limit],
        )
        return [pk for (pk,) in cursor.fetchall()]


def snippets(query: str, ids) -> dict:
    """``{page id: HTML excerpt}`` for those pages only: building an excerpt is the costly part
    of a search, so it is done for what is shown, not for everything found."""
    expression = match_expression(query)
    ids = list(ids)
    if not expression or not ids:
        return {}
    marks = ", ".join(["%s"] * len(ids))
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT page_id, snippet({TABLE}, -1, %s, %s, '…', 12) FROM {TABLE} "
            f"WHERE {TABLE} MATCH %s AND lang = %s AND page_id IN ({marks})",
            [_OPEN, _CLOSE, expression, _language(), *ids],
        )
        return {pk: _highlight(text) for pk, text in cursor.fetchall()}


def search(query: str, limit: int = 200) -> list[tuple[int, str]]:
    """``[(page id, HTML snippet)]`` of the pages containing all the words, best first."""
    ids = find(query, limit)
    found = snippets(query, ids)
    return [(pk, found[pk]) for pk in ids if pk in found]
