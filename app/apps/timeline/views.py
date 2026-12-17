from django.shortcuts import render
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_GET

from setup.modules import CALENDAR, module_required
from timeline.models import Calendar, CalendarEntry, Era, Season
from timeline.payload import timeline_data
from timeline.utils import CalendarContext, format_instant, visible_entries


@require_GET
@module_required(CALENDAR)
def calendar(request, slug=None):
    cal = Calendar.get_active_calendar()
    entries = []
    if cal:
        entries = visible_entries(request, cal, CalendarContext(cal))
    return render(request, "calendar.html", {"calendar": cal, "entries": entries})


@require_GET
@module_required(CALENDAR)
def calendar_timeline(request):
    cal = Calendar.get_active_calendar()
    if not cal:
        return render(request, "timeline.html", {"calendar": None})
    context = CalendarContext(cal)
    data = timeline_data(
        request, context, visible_entries(request, cal, context, labelled=False)
    )
    return render(
        request,
        "timeline.html",
        {
            "calendar": cal,
            "data": data,
            "types": data["filters"]["types"],
            "tags": data["filters"]["tags"],
            "campaigns": data["filters"]["campaigns"],
        },
    )


@require_GET
@module_required(CALENDAR)
def calendar_overview(request):
    cal = Calendar.get_active_calendar()

    if not cal:
        message = _("No calendar has been defined yet.")
        return render(request, "calendar.html", {"message": message})

    # Mois
    months = list(cal.months.order_by("order"))
    year_len = sum(m.length_days for m in months)

    # Seasons + segments (wrapping ones included)
    seasons = (
        Season.objects.filter(calendar=cal)
        .prefetch_related("segments")
        .order_by("order", "id")
    )

    def seg_label(seg):
        return f"{seg.start_day} {months[seg.start_month_order - 1].name} → {seg.end_day} {months[seg.end_month_order - 1].name}"

    seasons_ctx = [
        {
            "name": s.name,
            "color": s.color,
            "icon": s.icon,
            "segments": [seg_label(seg) for seg in s.segments.all()],
        }
        for s in seasons
    ]

    eras = (
        Era.objects.filter(calendar=cal)
        .select_related("start", "end", "start__month", "end__month")
        .order_by("order", "start_ordinal", "id")
    )

    # "Current date" = the latest recorded date
    latest = None
    latest_inst = None
    entries = CalendarEntry.objects.select_related(
        "span", "span__start", "span__end"
    ).filter(calendar=cal)
    for e in entries:
        cand = e.span.end or e.span.start
        if latest is None or cand.ordinal > latest:
            latest = cand.ordinal
            latest_inst = cand

    current_date = None
    current_season = None
    if latest_inst:
        current_date, current_season = format_instant(latest_inst)

    ctx = {
        "calendar": cal,
        "months": months,
        "weekdays": cal.weekdays,
        "months_count": len(months),
        "weekdays_count": cal.total_weekdays(),
        "year_len": year_len,
        "seasons": seasons_ctx,
        "eras": eras,
        "current_date": current_date,
        "current_season": current_season,
    }
    return render(request, "calendar_overview.html", ctx)
