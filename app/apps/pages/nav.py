"""The navigation sidebar: the same on every page, so built once and kept.

What the sidebar shows is the groups of the navigation, their root pages, and the branch that leads
to the page being read (the other branches were always folded away by the stylesheet: they are no
longer sent at all). A wiki of five thousand pages therefore sends a few dozen links, not five
thousand.

Two caches, both under the version of ``pages.access`` (so a change of a page, of a group or of
a right empties them):

- the *structure* of the wiki (titles, parents, order...), the same for everybody; each worker
  keeps its copy in memory, checked against the version, so that a request does not even unpickle it;
- the *HTML* of the sidebar, per visitor profile, language and current page.
"""

from django.core.cache import cache
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import mark_safe

from multilingual import context as content_language
from pages import access
from setup.languages import render_key
from setup.page_types import PAGE_TYPES
from setup.services import get_instance_settings

TTL = 3600

_local = (None, None)  # (version, structure) of this worker


def _build_structure() -> dict:
    from pages.models import NavGroup, Page, PageSlugAlias

    parent, slug, titled, nodes, children, roots = {}, {}, {}, {}, {}, []
    rows = Page.objects.order_by("title").values_list(
        "pk",
        "parent_id",
        "slug",
        "title",
        "type",
        "icon",
        "nav_group_id",
        "level",
        "is_published",
        "show_in_nav",
    )
    for pk, parent_id, page_slug, title, kind, icon, group_id, level, live, nav in rows:
        parent[pk] = parent_id
        slug[pk] = page_slug
        titled[pk] = title
        if live and nav:
            nodes[pk] = (title, kind, icon, level)
            if parent_id is None:
                if group_id is not None:
                    roots.append((pk, group_id))
            else:
                children.setdefault(parent_id, []).append(pk)
    groups = {
        pk: (name, color, order)
        for pk, name, color, order in NavGroup.objects.values_list(
            "pk", "name", "color", "order"
        )
    }
    # A child counts only under a parent that is itself in the navigation.
    children = {p: kids for p, kids in children.items() if p in nodes}
    titles, group_names = _translated_titles()
    return {
        "parent": parent,
        "slug": slug,
        # Every page, hidden or not, and the former addresses: what [[links]] are looked up in.
        "title": titled,
        "aliases": dict(PageSlugAlias.objects.values_list("slug", "page_id")),
        "nodes": nodes,
        "children": children,
        "roots": roots,
        "groups": groups,
        "titles": titles,
        "group_names": group_names,
    }


def _translated_titles() -> tuple[dict, dict]:
    """``{language: {page id: title}}`` and ``{language: {group id: name}}`` of what is translated.

    Only the titles are read from the translations (not the texts of the pages), and only when
    the multilingual module is on.
    """
    if not get_instance_settings().multilingual_enabled:
        return {}, {}
    from django.contrib.contenttypes.models import ContentType
    from django.db.models.fields.json import KeyTextTransform

    from multilingual.models import Translation

    def read(model, field):
        found = {}
        rows = (
            Translation.objects.filter(
                content_type=ContentType.objects.get_for_model(model)
            )
            .annotate(text=KeyTextTransform(field, "data"))
            .exclude(text__isnull=True)
            .values_list("language", "object_id", "text")
        )
        for language, pk, text in rows:
            # (An empty text is skipped here: comparing a JSON text with "" fails on SQLite.)
            if text:
                found.setdefault(language, {})[pk] = text
        return found

    from pages.models import NavGroup, Page

    return read(Page, "title"), read(NavGroup, "name")


def structure() -> dict:
    global _local
    current = access.version()
    if _local[0] == current:
        return _local[1]
    key = f"nav2:{current}"
    data = cache.get(key)
    if data is None:
        data = _build_structure()
        cache.set(key, data, TTL)
    _local = (current, data)
    return data


def page_url(path: str) -> str:
    """The address of a page, in the language being used: without the prefix the visitor would
    pay an error and a redirect (two requests) for each click."""
    return reverse("page-detail", kwargs={"path": path})


def _path(nav: dict, pk: int) -> str:
    segments = []
    while pk is not None:
        segments.append(nav["slug"][pk])
        pk = nav["parent"][pk]
    return "/".join(reversed(segments))


def path_of(pk: int) -> str | None:
    """The URL path of a saved page, without a query; ``None`` when the wiki does not know it."""
    nav = structure()
    return _path(nav, pk) if pk in nav["parent"] else None


def _node(nav, pk, visible, open_ids, current_id, language=None) -> str:
    title, kind, icon, level = nav["nodes"][pk]
    title = nav["titles"].get(language, {}).get(pk, title)
    is_open = pk in open_ids
    is_current = pk == current_id
    type_class = f"type-{kind}" if kind in PAGE_TYPES else ""
    if icon:
        glyph = f'<span class="{escape(icon)}"></span>'
    elif kind in PAGE_TYPES:
        glyph = f'<i class="{escape(PAGE_TYPES[kind].icon)} type-icon" aria-hidden="true"></i>'
    else:
        glyph = ""
    state = (" is-open" if is_open else "") + (" is-current" if is_current else "")
    colours = (
        "bg-[var(--neutral-200)] text-[var(--text)] font-medium"
        if is_current
        else "text-[var(--neutral-700)] hover:bg-[var(--neutral-200)] hover:text-[var(--text)]"
    )
    kids = ""
    if is_open:  # the other branches are folded away: not sent
        shown = [c for c in nav["children"].get(pk, ()) if c in visible.pages]
        if shown:
            inner = "".join(
                _node(nav, c, visible, open_ids, current_id, language) for c in shown
            )
            kids = f'<ul class="nav-children ml-4 border-l pl-3 space-y-1">{inner}</ul>'
    return (
        f'<li class="nav-node {type_class} level-{level}{state}">'
        f'<a class="nav-link group flex items-center gap-2 rounded-md px-2 py-1.5 text-sm {colours} transition" '
        f'href="{escape(page_url(_path(nav, pk)))}">{glyph}'
        f'<span class="truncate">{escape(title)}</span></a>{kids}</li>'
    )


def _render(user, current_id) -> str:
    nav = structure()
    visible = access.visible(user)

    open_ids = set()
    pk = current_id
    while pk is not None and pk in nav["parent"]:
        if pk in nav["nodes"]:
            open_ids.add(pk)
        pk = nav["parent"][pk]
    if current_id not in nav["nodes"]:
        open_ids = set()

    by_group = {}
    for pk, group_id in nav["roots"]:
        if pk in visible.pages and group_id in visible.navgroups:
            by_group.setdefault(group_id, []).append(pk)

    parts = ['<aside class="sidebar-nav" aria-label="Navigation">']
    ordered = sorted(by_group, key=lambda g: nav["groups"][g][2])
    language = content_language.active()  # None: the titles as they are stored
    for index, group_id in enumerate(ordered):
        name, color, _order = nav["groups"][group_id]
        name = nav["group_names"].get(language, {}).get(group_id, name)
        style = f' style="--group-color: {escape(color)}"' if color else ""
        title_style = f' style="color: {escape(color)}"' if color else ""
        spacing = " mt-6" if index else ""
        roots = "".join(
            _node(nav, pk, visible, open_ids, current_id, language)
            for pk in by_group[group_id]
        )
        parts.append(
            f'<div class="nav-group{spacing}"{style}>'
            f'<div class="nav-group-title text-xs font-semibold uppercase tracking-wide '
            f'text-[var(--neutral-500)] mb-2 select-none"{title_style}>{escape(name)}</div>'
            f'<ul class="nav-tree space-y-1">{roots}</ul></div>'
        )
    parts.append("</aside>")
    return "".join(parts)


def sidebar_html(user, current_page=None):
    current_id = getattr(current_page, "pk", None)
    key = (
        f"sidebar:{access.version()}:{access.profile(user)}:{render_key()}:{current_id}"
    )
    html = cache.get(key)
    if html is None:
        html = _render(user, current_id)
        cache.set(key, html, TTL)
    return mark_safe(html)
