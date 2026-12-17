from datetime import date

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.roles import can_see_gm_notes
from campaigns.links import sessions_mentioning
from core.certainty import CONFIRMED
from core.utils.markdown import common_text, render_markdown, strip_gm_notes
from health import mentions
from multilingual import context as content_language
from multilingual.decorators import content_language_from_query
from pages import access
from pages import search as page_search
from pages.models import Page, PageFlag, Relation, Tag
from pages.recent import recent_pages
from pages.services import pages_mentioning, resolve_page_by_path_for_user
from pages.utils import extract_first_image_url, extract_first_paragraph
from setup.modules import CALENDAR, CAMPAIGNS, HEALTH, is_enabled
from setup.services import get_instance_settings
from timeline.models import CalendarEntry
from timeline.utils import label_entries


def _unlinked_mentions(page, request) -> int:
    """How many pages the text names without linking to them, for whoever can link them."""
    # The count leads to the admin: staff only. Tested first, as it costs nothing, while asking
    # for a permission loads all those of the visitor (two queries).
    if not (
        request.user.is_staff
        and is_enabled(HEALTH, request)
        and request.user.has_perm("pages.change_page")
        and page.can_edit(request.user)
    ):
        return 0
    text = page.content_md
    if content_language.active():  # the editor works on the main language
        text = Page.objects.values_list("content_md", flat=True).get(pk=page.pk)
    return mentions.count_for(page, text)


def _flags_of(user, page) -> set[str]:
    """The marks the visitor put on the page (none for a visitor who is not signed in)."""
    if not user.is_authenticated:
        return set()
    return set(
        PageFlag.objects.filter(user=user, page=page).values_list("kind", flat=True)
    )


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
            "span", "span__start__month", "span__end__month", "calendar"
        ).filter(page=page)
    calendar_entries = list(entries_qs)
    label_entries(calendar_entries)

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
        "page_flags": _flags_of(request.user, page),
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
    # The paragraph is one of the text every version shares: the preview is not a tab.
    may_see = can_see_gm_notes(request.user)
    source = page.content_md if may_see else strip_gm_notes(page.content_md)
    content_html = render_markdown(
        extract_first_paragraph(common_text(source)), gm_notes=may_see, source=page.pk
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
            "certainty": page.get_certainty_display() if page.certainty else "",
            "certainty_hint": page.certainty_hint,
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
    confirmed = request.GET.get("confirmed") == "1"
    results = []
    if q:
        # Only what the visitor may read, best match first; the excerpts and the pages are
        # fetched for the fifty shown, not for everything found.
        readable = access.visible_page_ids(request.user)
        found = [pk for pk in page_search.find(q) if pk in readable]
        if confirmed:
            sure = set(
                Page.objects.filter(pk__in=found, certainty=CONFIRMED).values_list(
                    "pk", flat=True
                )
            )
            found = [pk for pk in found if pk in sure]
        ids = found[:50]
        excerpts = page_search.snippets(q, ids)
        pages = Page.objects.defer("content_md").in_bulk(ids)
        for pk in ids:
            page = pages.get(pk)
            if page and page.is_published:
                results.append({"page": page, "snippet": excerpts.get(pk, "")})
    return render(
        request, "search.html", {"q": q, "confirmed": confirmed, "results": results}
    )


FLAG_KINDS = {kind for kind, _label in PageFlag.KIND_CHOICES}


@require_POST
@login_required
def toggle_flag(request, pk: int, kind: str):
    """Put a mark on a page, or take it off. Answers 404 for a page the visitor may not read, as
    for one that does not exist."""
    if kind not in FLAG_KINDS or pk not in access.visible_page_ids(request.user):
        raise Http404
    page = get_object_or_404(Page.objects.reachable(), pk=pk)
    flag, created = PageFlag.objects.get_or_create(
        user=request.user, page=page, kind=kind
    )
    if not created:
        flag.delete()
    # Two fixed places, never an address taken from the request.
    where = reverse("my-flags") if request.POST.get("next") == "list" else None
    return HttpResponseRedirect(where or page.get_absolute_url(), status=303)


@require_GET
@login_required
def my_flags(request):
    """The pages the visitor marked, by kind, newest mark first. Read again at each visit: a page
    that became unreadable (or unpublished) since is left out, and the mark is kept."""
    flags = list(PageFlag.objects.filter(user=request.user))
    readable = access.visible_page_ids(request.user)
    pages = Page.objects.reachable().filter(
        pk__in={f.page_id for f in flags if f.page_id in readable}
    )
    by_id = {page.pk: page for page in pages.select_related("parent")}
    sections = []
    for kind, label in PageFlag.KIND_CHOICES:
        rows = [
            {"page": by_id[f.page_id], "since": f.created_at}
            for f in flags
            if f.kind == kind and f.page_id in by_id
        ]
        sections.append({"kind": kind, "title": label, "rows": rows})
    return render(request, "favourites.html", {"sections": sections})
