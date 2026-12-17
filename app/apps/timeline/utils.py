from campaigns.links import readable_campaigns
from pages.models import Page
from setup.modules import CAMPAIGNS, is_enabled
from timeline.models import CalendarEntry, CalendarInstant, Era, Season


def entry_visible_for(user, entry: CalendarEntry) -> bool:
    """The rule for one entry, asked of the database; ``visible_entries`` applies it to a whole
    calendar at once."""
    if entry.page_id:
        return entry.page.has_access(user)
    if entry.session_id:
        return entry.session.has_access(user)
    # Pure entry (title/desc) => public (change if you want to manage visibility on Entry)
    return True


class CalendarContext:
    """What names a date of one calendar (months, eras, seasons), read once.

    Naming the date of each entry one by one would read the same four tables again for every one
    of them.
    """

    def __init__(self, calendar):
        self.calendar = calendar
        self.months = list(calendar.months.order_by("order"))
        self.year_length = sum(month.length_days for month in self.months)
        self._month_starts = []
        total = 0
        for month in self.months:
            self._month_starts.append(total)
            total += month.length_days
        self.eras = list(
            Era.objects.filter(calendar=calendar).order_by("order", "start_ordinal")
        )
        self.seasons = list(
            Season.objects.filter(calendar=calendar)
            .prefetch_related("segments")
            .order_by("order")
        )
        # The days of the year of each segment are worked out once, not at every question.
        self._segments = [
            (
                season,
                self.day_of_year(segment.start_month_order, segment.start_day),
                self.day_of_year(segment.end_month_order, segment.end_day),
            )
            for season in self.seasons
            for segment in season.segments.all()
        ]

    def day_of_year(self, month_order: int, day: int) -> int:
        """0-index: 1st day of the year => 0 (as ``Calendar.day_of_year``, without a query). A
        month that does not exist counts as the end of the year, never as an error."""
        index = max(0, month_order - 1)
        start = (
            self._month_starts[index]
            if index < len(self._month_starts)
            else self.year_length
        )
        return start + (day - 1)

    def era_for(self, ordinal: int):
        for era in self.eras:
            if era.contains_ordinal(ordinal):
                return era
        return None

    def season_for(self, doy: int):
        for season, start, end in self._segments:
            if start <= end:
                found = start <= doy <= end
            else:  # wraps the end of the year (e.g., Winter: Nov -> Feb)
                found = doy >= start or doy <= end
            if found:
                return season
        return None

    def labels(self, instant: CalendarInstant) -> dict:
        era = self.era_for(instant.ordinal)
        doy = self.day_of_year(instant.month.order, instant.day)
        return {
            "era": era,
            "era_label": (era.abbrev or era.name) if era else None,
            "season": self.season_for(doy),
        }

    def date_label(self, instant: CalendarInstant) -> str:
        """12 Ventoran 102 AR (with ~ if vague, and era if any)."""
        era = self.era_for(instant.ordinal)
        era_label = f" {era.abbrev or era.name}" if era else ""
        vague = "~" if instant.is_vague else ""
        return f"{vague}{instant.day} {instant.month.name} {instant.year}{era_label}"

    def format(self, instant: CalendarInstant):
        """The date as ``date_label`` writes it, and the name of the season."""
        season = self.season_for(self.day_of_year(instant.month.order, instant.day))
        return self.date_label(instant), season.name if season else None


def label_entries(entries) -> None:
    """Sets ``era_label``, ``era`` and ``season`` on entries that were read with their span, its
    start (and the month of it): the calendar is read once, not once per entry."""
    contexts: dict[int, CalendarContext] = {}
    for entry in entries:
        context = contexts.get(entry.calendar_id)
        if context is None:
            context = contexts[entry.calendar_id] = CalendarContext(entry.calendar)
        meta = context.labels(entry.span.start)
        entry.era_label = meta["era_label"]
        entry.era = meta["era"]
        entry.season = meta["season"]


def instant_labels(inst: CalendarInstant, context: CalendarContext | None = None):
    return (context or CalendarContext(inst.calendar)).labels(inst)


def format_instant(inst: CalendarInstant, context: CalendarContext | None = None):
    return (context or CalendarContext(inst.calendar)).format(inst)


def visible_entries(
    request, calendar, context: CalendarContext, labelled: bool = True
) -> list[CalendarEntry]:
    """The entries of ``calendar`` that the visitor may see, in order, named with their era and
    season (unless ``labelled`` is false: the timeline has no use for them).

    A page that is not published, or under one that is not, is left out, as in the graph (its
    address answers 404). While the campaigns module is off, an entry may stay, but nothing of the
    session or its campaign shows.
    """
    user = request.user
    campaigns_on = is_enabled(CAMPAIGNS, request)
    # Asked even while the campaigns module is off: a private campaign stays private.
    readable = set(readable_campaigns(user).values_list("pk", flat=True))
    queryset = (
        CalendarEntry.objects.select_related(
            "span__start__month", "span__end__month", "page", "session__campaign"
        )
        .prefetch_related("page__tags")
        .filter(calendar=calendar)
        .order_by("span__start_ordinal", "id")
    )
    rows = list(queryset)
    # A page under one that is not published answers 404: its title must not show either.
    reachable = set(
        Page.objects.reachable()
        .filter(pk__in={row.page_id for row in rows if row.page_id})
        .values_list("pk", flat=True)
    )
    entries = []
    for entry in rows:
        if entry.page_id:
            # The page decides: a session beside it only shows if the visitor may read it.
            if entry.page_id not in reachable or not entry.page.has_access(user):
                continue
            if entry.session_id and (
                not campaigns_on or entry.session.campaign_id not in readable
            ):
                entry.session = None  # for display only: never saved
        elif entry.session_id:
            if entry.session.campaign_id not in readable:
                continue
            if not campaigns_on:
                if not entry.title:
                    continue
                entry.session = None
        if (
            not labelled
        ):  # the timeline names the dates itself, with no era or season to attach
            entries.append(entry)
            continue
        meta = context.labels(entry.span.start)
        entry.era_label = meta["era_label"]
        entry.era = meta["era"]
        entry.season = meta["season"]
        entries.append(entry)
    return entries
