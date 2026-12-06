from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from campaigns.models import Campaign, Session
from setup.modules import CALENDAR, CAMPAIGNS, is_enabled, module_required
from timeline.models import CalendarEntry
from timeline.utils import instant_labels


@require_GET
@module_required(CAMPAIGNS)
def campaign_list(request):
    camps = [c for c in Campaign.objects.all() if c.has_access(request.user)]
    return render(request, "campaign_list.html", {"campaigns": camps})


@require_GET
@module_required(CAMPAIGNS)
def campaign_detail(request, slug):
    camp = get_object_or_404(Campaign, slug=slug)
    if not camp.has_access(request.user):
        raise Http404
    sessions = (
        camp.sessions.select_related("campaign")
        .prefetch_related("entities")
        .order_by("-date", "-id")
    )
    return render(
        request, "campaign_detail.html", {"campaign": camp, "sessions": sessions}
    )


@require_GET
@module_required(CAMPAIGNS)
def session_detail(request, slug, session_id):
    camp = get_object_or_404(Campaign, slug=slug)
    sess = get_object_or_404(Session, pk=session_id, campaign=camp)
    if not sess.has_access(request.user):
        raise Http404
    entities = [
        p
        for p in sess.entities.select_related("nav_group")
        if p.has_access(request.user)
    ]
    session_entries = []
    if is_enabled(CALENDAR, request):
        session_entries = list(
            CalendarEntry.objects.select_related(
                "span", "span__start", "span__end", "calendar"
            ).filter(session=sess)
        )
    for e in session_entries:
        meta = instant_labels(e.span.start)
        e.era_label = meta["era_label"]
        e.era = meta["era"]
        e.season = meta["season"]

    return render(
        request,
        "session_detail.html",
        {
            "campaign": camp,
            "session": sess,
            "entities": entities,
            "session_entries": session_entries,
        },
    )
