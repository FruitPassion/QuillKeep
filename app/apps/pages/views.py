from datetime import date

from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from accounts.roles import can_see_gm_notes
from campaigns.links import sessions_mentioning
from core.utils.markdown import render_markdown, strip_gm_notes
from health import mentions
from multilingual import context as content_language
from multilingual.decorators import content_language_from_query
from pages import access
from pages import search as page_search
from pages.models import Page, Relation, Tag
from pages.recent import recent_pages
from pages.services import pages_mentioning, resolve_page_by_path_for_user
from pages.utils import extract_first_image_url, extract_first_paragraph
from setup.modules import CALENDAR, CAMPAIGNS, HEALTH, is_enabled
from setup.services import get_instance_settings
from timeline.models import CalendarEntry
from timeline.utils import instant_labels


def _unlinked_mentions(page, request) -> int:
    """How many pages the text names without linking to them, for whoever can link them."""
    if not (
        is_enabled(HEALTH, request)
        and request.user.has_perm("pages.change_page")
        and page.can_edit(request.user)
    ):
        return 0
    text = page.content_md
    if content_language.active():  # the editor works on the main language
        text = Page.objects.values_list("content_md", flat=True).get(pk=page.pk)
    return mentions.count_for(page, text)


def _relations(outs, ins, user) -> list[dict]:
    """The relations of a page in one list, each worded from its side and naming the other page."""
    found = [(r.label_from_source, r.target, r) for r in outs] + [
        (r.label_from_target, r.source, r) for r in ins
    ]
    rows = [
        {"label": str(label), "page": other, "description": relation.description}
        for label, other, relation in found
        if other.has_access(user)
    ]
    return sorted(
        rows, key=lambda r: (r["label"].casefold(), r["page"].title.casefold())
    )


def _newest_first(sessions) -> list:
    """By date, the newest first; those without a date come last."""
    return sorted(
        sessions,
        key=lambda s: (s.date is not None, s.date or date.min, s.pk),
        reverse=True,
    )


@require_GET
def page_detail(request, path=""):
    page = resolve_page_by_path_for_user(path, request.user)
    is_folder = page.content_md.strip() == ""

    children_all = (
        page.get_children().filter(is_published=True).select_related("nav_group")
    )
    children = [c for c in children_all if c.has_access(request.user)]

    outs = Relation.objects.select_related("target").filter(source=page)
    ins = Relation.objects.select_related("source").filter(target=page)

    related_sessions, backlink_sessions = [], []
    if is_enabled(CAMPAIGNS, request):
        sess_qs = page.sessions.select_related("campaign").order_by("-date", "-id")[:5]
        related_sessions = [s for s in sess_qs if s.has_access(request.user)]
        backlink_sessions = sessions_mentioning(
            page, request.user, exclude=related_sessions
        )

    entries_qs = CalendarEntry.objects.none()
    if is_enabled(CALENDAR, request):
        entries_qs = CalendarEntry.objects.select_related(
            "span", "span__start", "span__end", "calendar"
        ).filter(page=page)
    calendar_entries = []
    for e in entries_qs:
        meta = instant_labels(e.span.start)
        e.era_label = meta["era_label"]
        e.era = meta["era"]
        e.season = meta["season"]
        calendar_entries.append(e)

    relations = _relations(outs, ins, request.user)
    sessions = _newest_first([*related_sessions, *backlink_sessions])

    ctx = {
        "page": page,
        "is_folder": is_folder,
        "children": children,
        "breadcrumbs": [
            a
            for a in page.get_ancestors(include_self=True)
            if a.has_access(request.user)
        ],
        "relations": relations,
        "sessions": sessions,
        "calendar_entries": calendar_entries,
        "backlink_pages": pages_mentioning(page, request.user),
        "unlinked_mentions": 0 if is_folder else _unlinked_mentions(page, request),
    }
    is_home = page.slug == "home" and page.parent_id is None
    if is_home and get_instance_settings(request).show_recent_pages:
        ctx["new_pages"], ctx["updated_pages"] = recent_pages(request.user, page)
    template = "folder.html" if is_folder else "page.html"
    return render(request, template, ctx)


@require_GET
@content_language_from_query
def page_preview(request, pk: int):
    try:
        page = Page.objects.get(pk=pk, is_published=True)
    except Page.DoesNotExist:
        raise Http404
    if not page.has_access(request.user):
        raise Http404

    # What the reader may not see is left out before choosing the first paragraph and the image.
    may_see = can_see_gm_notes(request.user)
    source = page.content_md if may_see else strip_gm_notes(page.content_md)
    content_html = render_markdown(
        extract_first_paragraph(source), gm_notes=may_see, source=page.pk
    )
    thumb = (
        page.cover_image.url if page.cover_image else extract_first_image_url(source)
    )

    return JsonResponse(
        {
            "title": page.title,
            "url": page.get_absolute_url(),
            "content_html": content_html,
            "thumb_url": thumb,
        }
    )


@require_GET
def tags_index(request):
    tags = Tag.objects.order_by("name")
    return render(request, "tags_index.html", {"tags": tags})


@require_GET
def tag_detail(request, slug):
    tag = get_object_or_404(Tag, slug=slug)
    # Dont show pages the user has no access to
    pages_qs = Page.objects.filter(tags=tag, is_published=True).select_related(
        "nav_group"
    )
    pages = [p for p in pages_qs if p.has_access(request.user)]
    return render(request, "tag_detail.html", {"tag": tag, "pages": pages})


def search(request):
    q = (request.GET.get("q") or "").strip()
    results = []
    if q:
        # Only what the visitor may read, best match first; the excerpts and the pages are
        # fetched for the fifty shown, not for everything found.
        readable = access.visible_page_ids(request.user)
        ids = [pk for pk in page_search.find(q) if pk in readable][:50]
        excerpts = page_search.snippets(q, ids)
        pages = Page.objects.defer("content_md").in_bulk(ids)
        for pk in ids:
            page = pages.get(pk)
            if page and page.is_published:
                results.append({"page": page, "snippet": excerpts.get(pk, "")})
    return render(request, "search.html", {"q": q, "results": results})
