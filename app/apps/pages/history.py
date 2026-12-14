"""The history of the texts of a page: title and Markdown, in every language.

Only the texts are kept. Where the page is, who may see it and its tags are not part of a
version: restoring one must never reopen a page that has been made secret since.
"""

import re
from difflib import SequenceMatcher

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from core.utils.markdown import strip_gm_notes
from multilingual.models import Translation
from multilingual.registry import spec_for
from multilingual.services import store
from pages.models import Page, PageRevision

CONTEXT_LINES = 3
# Below this likeness, two lines have too little in common for marking words to help.
MIN_LINE_RATIO = 0.3


def current_state(page_pk: int) -> dict:
    """The texts of a page as stored now (``values()``: never translated on the way out)."""
    state = Page.objects.filter(pk=page_pk).values("title", "content_md").get()
    fields = spec_for(Page).fields
    rows = Translation.objects.filter(
        content_type=ContentType.objects.get_for_model(Page), object_id=page_pk
    ).values_list("language", "data")
    state["translations"] = {
        language: {name: data[name] for name in fields if data.get(name)}
        for language, data in rows
    }
    return state


def state_of(revision: PageRevision) -> dict:
    return {
        "title": revision.title,
        "content_md": revision.content_md,
        "translations": revision.translations,
    }


def _normalized(text: str) -> str:
    # A browser sends CRLF and the form strips the ends: neither is a change of the text.
    return "\n".join(text.splitlines()).strip()


def _read(name: str, text: str) -> str:
    """A text as its readers meet it: without GM notes, nor the blank lines around them."""
    if name == "content_md":
        text = strip_gm_notes(text)
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def same(first: dict, second: dict, readers_only: bool = False) -> bool:
    """Whether two states hold the same texts; ``readers_only``: as far as a reader who does
    not see the GM notes can tell."""

    def flat(state):
        texts = {("", name): state[name] for name in ("title", "content_md")}
        for language, data in state["translations"].items():
            texts.update({(language, name): text for name, text in data.items()})
        if readers_only:
            return {key: _read(key[1], text) for key, text in texts.items()}
        return {key: _normalized(text) for key, text in texts.items()}

    return flat(first) == flat(second)


def record(page_pk: int, author=None, restored_from=None, created_at=None):
    """Keeps the current texts as a new version, unless the latest one already has them."""
    state = current_state(page_pk)
    latest = PageRevision.objects.filter(page_id=page_pk).first()
    if latest and same(state_of(latest), state):
        return None
    extra = {"created_at": created_at} if created_at else {}
    if latest and not same(state_of(latest), state, readers_only=True):
        # update(): the page itself is not saved again.
        Page.objects.filter(pk=page_pk).update(
            text_changed_at=created_at or timezone.now()
        )
    return PageRevision.objects.create(
        page_id=page_pk,
        author=author,
        restored_from=restored_from,
        **state,
        **extra,
    )


def keep_current(page_pk: int):
    """Called before a change: keeps what is about to be replaced, if no version holds it.

    That is the case of a page written before the history existed, or changed outside the
    admin. Its author is unknown.
    """
    if PageRevision.objects.filter(page_id=page_pk).exists():
        return record(page_pk)
    updated_at = Page.objects.values_list("updated_at", flat=True).get(pk=page_pk)
    return record(page_pk, created_at=updated_at)


@transaction.atomic
def restore(revision: PageRevision, author):
    """Puts the texts of ``revision`` back on its page, as a new version."""
    page = Page.objects.get(pk=revision.page_id)
    keep_current(page.pk)
    now = current_state(page.pk)
    page.title = revision.title
    page.content_md = revision.content_md
    page.save()  # signals: links, search index, image usages
    for language in {*now["translations"], *revision.translations}:
        if language in dict(settings.LANGUAGES):
            store(page, language, revision.translations.get(language, {}))
    return record(page.pk, author=author, restored_from=revision)


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


def _row(kind: str, html: str = "") -> dict:
    return {"kind": kind, "html": mark_safe(html)}


def _words(old: str, new: str) -> tuple[str, str]:
    """Both lines, escaped, with the words that differ in ``<del>`` and ``<ins>``."""
    a, b = (re.findall(r"\s+|\w+|[^\w\s]+", line) for line in (old, new))
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    if matcher.ratio() < MIN_LINE_RATIO:
        return escape(old), escape(new)
    before, after = [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        left, right = escape("".join(a[i1:i2])), escape("".join(b[j1:j2]))
        if tag == "equal":
            before.append(left)
            after.append(right)
            continue
        if left:
            before.append(f"<del>{left}</del>")
        if right:
            after.append(f"<ins>{right}</ins>")
    return "".join(before), "".join(after)


def diff(old: str, new: str) -> list[dict]:
    """The changed lines of a text with a few lines around them; [] if nothing changed.

    Rows are ``{"kind": "context" | "del" | "add" | "gap", "html": ...}``.
    """
    a, b = _normalized(old).splitlines(), _normalized(new).splitlines()
    if a == b:
        return []
    rows, shown_until = [], 0
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    for group in matcher.get_grouped_opcodes(CONTEXT_LINES):
        if group[0][1] > shown_until:
            rows.append(_row("gap"))
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                rows.extend(_row("context", escape(line)) for line in a[i1:i2])
                continue
            removed = [escape(line) for line in a[i1:i2]]
            added = [escape(line) for line in b[j1:j2]]
            for index, (before, after) in enumerate(zip(a[i1:i2], b[j1:j2])):
                removed[index], added[index] = _words(before, after)
            rows.extend(_row("del", html) for html in removed)
            rows.extend(_row("add", html) for html in added)
        shown_until = group[-1][2]
    if shown_until < len(a):
        rows.append(_row("gap"))
    return rows


def compare(old: dict, new: dict) -> list[tuple[str, list[dict]]]:
    """``(label, rows)`` for each text that differs between two states."""
    labels = {"title": _("Title"), "content_md": _("Content")}
    changes = [(labels[name], diff(old[name], new[name])) for name in labels]
    languages = {*old["translations"], *new["translations"]}
    for code, language_name in settings.LANGUAGES:
        if code not in languages:
            continue
        for name, label in labels.items():
            rows = diff(
                old["translations"].get(code, {}).get(name, ""),
                new["translations"].get(code, {}).get(name, ""),
            )
            changes.append((f"{label} ({language_name})", rows))
    return [(label, rows) for label, rows in changes if rows]
