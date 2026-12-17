"""What the timeline page sends to the browser: dates as numbers, and only what a reader may see.

The text of an entry (``description_md``) does not leave: the timeline names things and points to
their page.
"""

import re

from pages.models import Page
from setup.modules import CAMPAIGNS, is_enabled
from timeline.models import CalendarEntry
from timeline.utils import CalendarContext

LIFE, EVENT, SESSION = "life", "event", "session"
# The colour of an era goes into a style in the browser: only a plain hexadecimal one is sent.
HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}")


def entry_title(entry: CalendarEntry) -> str:
    if entry.title:
        return entry.title
    if entry.page_id:
        return entry.page.title
    if entry.session_id:
        return entry.session.title
    return ""


def entry_lane(entry: CalendarEntry) -> str:
    """Which line an entry is drawn on: a session, the life of a character (a character with a
    start and an end), or an event (a point, or a stretch of time)."""
    if entry.session_id:
        return SESSION
    if (
        entry.page_id
        and entry.page.type == Page.TYPE_PERSON
        and entry.span.end_ordinal is not None
    ):
        return LIFE
    return EVENT


def entry_url(entry: CalendarEntry) -> str | None:
    if entry.page_id:
        return entry.page.get_absolute_url()
    if entry.session_id:
        return entry.session.get_absolute_url()
    return None


def timeline_data(
    request, context: CalendarContext, entries: list[CalendarEntry]
) -> dict:
    """The calendar, its eras and the entries to draw, with the filters they offer."""
    types = {code: str(label) for code, label in Page.TYPE_CHOICES if code and label}
    used_types, used_tags, used_campaigns = {}, {}, {}
    rows = []
    for entry in entries:
        span = entry.span
        start, end = span.start, span.end
        when = context.date_label(start)
        if end is not None:
            when = f"{when} → {context.date_label(end)}"
        row = {
            "title": entry_title(entry),
            "start": span.start_ordinal,
            "end": span.end_ordinal,
            "when": when,
            "lane": entry_lane(entry),
            "url": entry_url(entry),
            "type": "",
            "tags": [],
            "campaign": None,
        }
        if entry.page_id:
            row["type"] = entry.page.type
            if entry.page.type in types:
                used_types[entry.page.type] = types[entry.page.type]
            for tag in entry.page.tags.all():
                row["tags"].append(tag.pk)
                used_tags[tag.pk] = tag.name
        if entry.session_id:
            campaign = entry.session.campaign
            row["campaign"] = campaign.pk
            used_campaigns[campaign.pk] = campaign.title
        rows.append(row)

    return {
        "calendar": {
            "name": context.calendar.name,
            "year_length": context.year_length,
            "months": [
                {"name": month.name, "length": month.length_days}
                for month in context.months
            ],
            "epoch_label": context.calendar.epoch_label,
        },
        "eras": [
            {
                "name": era.name,
                "abbrev": era.abbrev,
                "color": era.color if HEX_COLOUR.fullmatch(era.color or "") else "",
                "start": era.start_ordinal,
                "end": era.end_ordinal,
            }
            for era in context.eras
        ],
        "entries": rows,
        "filters": {
            "types": used_types,
            "tags": used_tags,
            "campaigns": used_campaigns if is_enabled(CAMPAIGNS, request) else {},
        },
    }
