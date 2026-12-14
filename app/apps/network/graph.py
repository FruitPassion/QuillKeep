"""The connection graph: pages, and what links or relates them.

The *structure* of the whole wiki is read once, in a fixed number of queries, and kept (in the
shared cache, and in each worker) under the versions of what it is made of. Each request then
keeps of it what the visitor may read: nothing about a page she cannot open leaves the server,
neither its node, nor a link to it, nor the names it alone writes.
"""

from collections import Counter

from django.core.cache import cache
from django.utils.translation import gettext_lazy as _

from core import versions
from health.wanted import create_url, missing_page_links, split_name, wanted_key
from multilingual import context as content_language
from pages import access, nav, wikilinks
from pages.models import Page, PageLink, Relation, Tag
from setup.modules import CALENDAR, is_enabled
from timeline.models import Calendar, CalendarEntry

TTL = 3600
# Around a page much linked to, two steps can reach most of the wiki: the closest are kept.
MAX_LOCAL_NODES = 200
LINK = "link"
# The families of connections the reader can show or hide; each relation type is in one of them
# (see frontend/graph/graph.js).
FAMILIES = (
    ("link", _("Links in texts")),
    ("family", _("Family")),
    ("hierarchy", _("Hierarchy and membership")),
    ("alliance", _("Alliances")),
    ("rivalry", _("Rivalries")),
    ("other", _("Other relations")),
)

_local = (None, None)  # (key, structure) of this worker


def _build(calendar_on: bool) -> dict:
    # Parents come before their children. A page under an unpublished one answers 404: it is
    # left out with it.
    rows = Page.objects.order_by("tree_id", "lft").values_list(
        "pk", "parent_id", "type", "is_published"
    )
    pages, roots = {}, {}
    for pk, parent_id, kind, published in rows:
        if published and (parent_id is None or parent_id in roots):
            roots[pk] = roots.get(parent_id, pk)
            pages[pk] = kind

    tags = {}
    for pk, tag_id in Page.tags.through.objects.values_list("page_id", "tag_id"):
        tags.setdefault(pk, []).append(tag_id)

    adjacent: dict = {}
    edges = []

    def connect(source, target, kind):
        edges.append((source, target, kind))
        adjacent.setdefault(source, set()).add(target)
        adjacent.setdefault(target, set()).add(source)

    links = (
        PageLink.objects.exclude(to_page=None)
        .values_list("from_page_id", "to_page_id")
        .order_by()
        .distinct()
    )
    for source, target in links:
        if source != target and source in pages and target in pages:
            connect(source, target, LINK)
    for source, target, kind in Relation.objects.values_list(
        "source_id", "target_id", "type"
    ):
        if source in pages and target in pages:
            connect(source, target, kind)

    # Unwritten pages: who names each, and how. The name shown is chosen per visitor.
    ghosts: dict = {}
    for page, slug, written, label in missing_page_links():
        if page.pk not in pages:
            continue
        folder, title = split_name(written)
        key = f"g:{wanted_key(slug, title)}"
        parent = wikilinks.resolve(folder) if folder else None
        ghosts.setdefault(key, []).append((page.pk, title or label, slug, parent))
        adjacent.setdefault(page.pk, set()).add(key)
        adjacent.setdefault(key, set()).add(page.pk)

    years: dict = {}
    calendar = Calendar.objects.first() if calendar_on else None
    if calendar:
        dated = (
            CalendarEntry.objects.filter(calendar=calendar)
            .exclude(page=None)
            .values_list("page_id", "span__start__year", "span__end__year")
        )
        for pk, start, end in dated:
            if pk in pages:
                years.setdefault(pk, []).append((start, start if end is None else end))

    return {
        "pages": pages,
        "roots": roots,
        "tags": tags,
        "edges": edges,
        "ghosts": ghosts,
        "adjacent": adjacent,
        "years": years,
    }


def structure(calendar_on: bool) -> dict:
    global _local
    key = f"graph:{access.version()}:{versions.graph.get()}:{int(calendar_on)}"
    if _local[0] == key:
        return _local[1]
    data = cache.get(key)
    if data is None:
        data = _build(calendar_on)
        cache.set(key, data, TTL)
    _local = (key, data)
    return data


class _View:
    """What one visitor may see of the structure."""

    def __init__(self, request):
        self.data = structure(is_enabled(CALENDAR, request))
        self.pages = self.data["pages"].keys() & access.visible_page_ids(request.user)

    def shows(self, key) -> bool:
        if isinstance(key, int):
            return key in self.pages
        return any(source in self.pages for source, *_ in self.data["ghosts"][key])

    def around(self, start: int, depth: int) -> tuple[set, bool]:
        """``start`` and what is at most ``depth`` steps from it, and whether some was left
        out."""
        kept, frontier = {start}, [start]
        for _step in range(depth):
            following = []
            for node in frontier:
                # Sorted so that the same pages are kept from one request to the next.
                for other in sorted(self.data["adjacent"].get(node, ()), key=str):
                    if other in kept or not self.shows(other):
                        continue
                    if len(kept) >= MAX_LOCAL_NODES:
                        return kept, True
                    kept.add(other)
                    following.append(other)
            frontier = following
        return kept, False


def neighbour_count(request, page) -> int:
    """How many points the graph around ``page`` shows beside it, unwritten pages included."""
    view = _View(request)
    if page.pk not in view.pages:
        return 0
    return sum(
        bool(view.shows(other)) for other in view.data["adjacent"].get(page.pk, ())
    )


def payload(request, around: int | None = None, depth: int = 1) -> dict | None:
    """The graph as sent to the browser; ``None`` when ``around`` is not a page the visitor may
    read."""
    view = _View(request)
    data = view.data
    truncated = False
    if around is None:
        kept = set(view.pages) | {key for key in data["ghosts"] if view.shows(key)}
    elif around in view.pages:
        kept, truncated = view.around(around, depth)
    else:
        return None

    wiki = nav.structure()
    titles = wiki["titles"].get(content_language.active(), {})
    types = dict(Page.TYPE_CHOICES)
    may_add = request.user.has_perm("pages.add_page")
    nodes, used_types, used_tags, used_folders = [], set(), set(), set()

    for key in sorted(kept, key=str):
        if isinstance(key, int):
            kind, root = data["pages"][key], data["roots"][key]
            tags = data["tags"].get(key, [])
            used_types.add(kind)
            used_tags.update(tags)
            used_folders.add(root)
            nodes.append(
                {
                    "id": str(key),
                    "title": titles.get(key, wiki["title"].get(key, "")),
                    "url": nav.page_url(nav.path_of(key) or ""),
                    "type": kind,
                    "folder": str(root),
                    "tags": [str(tag) for tag in tags],
                    "years": data["years"].get(key, []),
                }
            )
            continue
        # Only what the pages the visitor reads write of this missing page.
        written = [row for row in data["ghosts"][key] if row[0] in view.pages]
        title = Counter(row[1] for row in written).most_common(1)[0][0]
        _source, _title, slug, parent = next(r for r in written if r[1] == title)
        nodes.append(
            {
                "id": key,
                "title": title,
                "ghost": True,
                "url": create_url(title, slug, parent) if may_add else "",
            }
        )

    edges = [
        {"source": str(a), "target": str(b), "kind": kind}
        for a, b, kind in data["edges"]
        if a in kept and b in kept
    ]
    edges += [
        {"source": str(source), "target": key, "kind": LINK}
        for key, rows in data["ghosts"].items()
        if key in kept
        for source in sorted({row[0] for row in rows})
        if source in kept
    ]

    # Pages of the same title are told apart by the page that holds them, when the reader may
    # read it.
    shared = Counter(node["title"] for node in nodes)
    for node in nodes:
        if node.get("ghost") or shared[node["title"]] < 2:
            continue
        parent = wiki["parent"].get(int(node["id"]))
        if parent in view.pages:
            node["context"] = titles.get(parent, wiki["title"].get(parent, ""))

    # A folder is offered when it holds something besides its own page.
    held = Counter(data["roots"][key] for key in kept if isinstance(key, int))
    return {
        "nodes": nodes,
        "edges": edges,
        "center": str(around) if around is not None else None,
        "truncated": truncated,
        "relations": {str(code): str(label) for code, label in Relation.Type.choices},
        "families": {code: str(label) for code, label in FAMILIES},
        "types": {
            kind: str(types[kind]) for kind in sorted(used_types) if types.get(kind)
        },
        "folders": {
            str(pk): titles.get(pk, wiki["title"].get(pk, ""))
            for pk in used_folders
            if held[pk] > 1
        },
        "tags": {
            str(tag.pk): tag.name
            for tag in (Tag.objects.filter(pk__in=used_tags) if used_tags else [])
        },
    }
