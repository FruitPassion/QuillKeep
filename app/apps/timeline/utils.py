from timeline.models import CalendarEntry, CalendarInstant, Era, Season


def entry_visible_for(user, entry: CalendarEntry) -> bool:
    if entry.page_id:
        return entry.page.has_access(user)
    if entry.session_id:
        return entry.session.has_access(user)
    # Pure entry (title/desc) => public (change if you want to manage visibility on Entry)
    return True


def resolve_era_for_ordinal(cal, ordv: int):
    # Eras are few - scan in memory
    eras = list(Era.objects.filter(calendar=cal).order_by("order", "start_ordinal"))
    for era in eras:
        if era.contains_ordinal(ordv):
            return era
    return None


def resolveseason_for_doy(cal, doy: int):
    seasons = list(
        Season.objects.filter(calendar=cal)
        .prefetch_related("segments")
        .order_by("order")
    )
    for s in seasons:
        for seg in s.segments.all():
            if seg.contains_doy(cal, doy):
                return s
    return None


def instant_labels(inst: CalendarInstant):
    cal = inst.calendar
    # era (handles year_in_era(None) when start undefined)
    era = resolve_era_for_ordinal(cal, inst.ordinal)
    era_label = None
    if era:
        era_label = era.abbrev or era.name

    # season
    doy = cal.day_of_year(inst.month.order, inst.day)
    season = resolveseason_for_doy(cal, doy)
    return {"era": era, "era_label": era_label, "season": season}


def format_instant(inst: CalendarInstant):
    """
    12 Ventoran 102 AR (with ~ if vague, and era if any)
    """
    meta = instant_labels(inst)
    era = f" {meta['era_label']}" if meta.get("era_label") else ""
    vague = "~" if getattr(inst, "is_vague", False) else ""
    label = f"{vague}{inst.day} {inst.month.name} {inst.year}{era}"
    season = meta.get("season").name if meta.get("season") else None
    return label, season
