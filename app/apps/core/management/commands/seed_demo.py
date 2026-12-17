"""Fills an empty wiki with a made-up world, for demos, screenshots and trying things out.

The world itself (about a hundred pages, a calendar, a campaign, map markers) is in
``core/demo/world.py``.
"""

from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from campaigns.models import Campaign, Session
from core.demo import world
from maps.models import Map, MapMarker
from pages.models import NavGroup, Page, Relation, Tag
from setup.modules import MAPS, is_enabled
from timeline.models import (
    Calendar,
    CalendarEntry,
    CalendarInstant,
    CalendarMonth,
    CalendarSpan,
    Era,
)

# Drawn for this project; same size as the image, in pixels.
MAP_IMAGE = Path(world.__file__).resolve().parent / "veyra.webp"
MAP_WIDTH, MAP_HEIGHT = 1600, 1100

MONTHS = (
    "Frostwane",
    "Thawmoon",
    "Marshrise",
    "Brightwater",
    "Highsun",
    "Saltharvest",
    "Mistfall",
    "Deepnight",
)


class Command(BaseCommand):
    help = (
        "Create a demo world (about a hundred pages, a map, a calendar, a campaign). "
        "Only on an empty wiki."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Run even if the wiki already has pages (adds the demo next to them).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if Page.objects.exists() and not options["force"]:
            raise CommandError(
                "This wiki already has pages. Use --force to add the demo anyway."
            )

        maps_on = is_enabled(MAPS)
        pages = self.create_pages(maps_on)
        for source, target, kind, description in world.RELATIONS:
            Relation.objects.create(
                source=pages[source],
                target=pages[target],
                type=kind,
                description=description,
            )
        self.create_calendar(pages)
        if maps_on:
            self.create_map(pages)
        self.create_campaign(pages)

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo world created: {len(pages)} pages, "
                f"{'1 map, ' if maps_on else ''}1 calendar, 1 campaign."
            )
        )

    def create_pages(self, maps_on: bool) -> dict[str, Page]:
        groups = {
            name: NavGroup.objects.get_or_create(name=name, defaults={"order": order})[
                0
            ]
            for name, order in world.GROUPS
        }
        tags = {name: Tag.objects.get_or_create(name=name)[0] for name in world.TAGS}
        has_home = Page.objects.filter(slug="home", parent=None).exists()
        pages: dict[str, Page] = {}
        for slug, title, group, kind, parent, page_tags, icon, text in world.PAGES:
            if slug == "home" and has_home:
                continue
            if slug == "isle-of-veyra" and maps_on:
                text += world.WORLD_MAP
            page = Page.objects.create(
                title=title,
                slug=slug,
                content_md=text,
                nav_group=groups[group],
                type=kind,
                certainty=world.CERTAINTY.get(slug, ""),
                parent=pages[parent] if parent else None,
                icon=icon,
            )
            page.tags.add(*(tags[name] for name in page_tags))
            pages[slug] = page
        return pages

    def create_calendar(self, pages: dict[str, Page]) -> None:
        calendar = Calendar.objects.create(
            name="Veyran calendar",
            weekdays=["Tideday", "Fogday", "Lanternday", "Saltday", "Windday"],
            epoch_label="Year of the Lantern",
        )
        for order, name in enumerate(MONTHS, start=1):
            CalendarMonth.objects.create(
                calendar=calendar, order=order, name=name, length_days=30
            )

        def instant(when):
            year, month, day = when
            return CalendarInstant.objects.get_or_create(
                calendar=calendar,
                year=year,
                month=calendar.months.get(order=month),
                day=day,
            )[0]

        for order, (name, abbrev, color, start, end) in enumerate(world.ERAS, start=1):
            Era.objects.create(
                calendar=calendar,
                name=name,
                abbrev=abbrev,
                order=order,
                color=color,
                start=instant(start),
                end=instant(end) if end else None,
            )
        for title, start, end, slug, description in world.ENTRIES:
            span = CalendarSpan.objects.create(
                calendar=calendar,
                start=instant(start),
                end=instant(end) if end else None,
            )
            CalendarEntry.objects.create(
                calendar=calendar,
                span=span,
                title=title,
                page=pages.get(slug) if slug else None,
                description_md=description,
            )

    def create_map(self, pages: dict[str, Page]) -> None:
        island = Map(
            title="Veyra",
            slug="veyra",
            width_px=MAP_WIDTH,
            height_px=MAP_HEIGHT,
            min_zoom=-2,
            max_zoom=1,
            default_zoom=-1,
        )
        with MAP_IMAGE.open("rb") as image:
            island.image.save("veyra.webp", File(image), save=False)
        island.save()
        # x from the left; y as on the image (from the top), turned into the map's from the bottom.
        for title, x, y, slug, description in world.MARKERS:
            MapMarker.objects.create(
                map=island,
                title=title,
                x=x,
                y=MAP_HEIGHT - y,
                page=pages[slug],
                description=description,
            )

    def create_campaign(self, pages: dict[str, Page]) -> None:
        title, description = world.CAMPAIGN
        campaign = Campaign.objects.create(title=title, description=description)
        for number, session_title, text, involved in world.SESSIONS:
            session = Session.objects.create(
                campaign=campaign,
                number=number,
                title=session_title,
                content_md=text,
            )
            session.entities.add(*(pages[slug] for slug in involved))
            self.date_session(session, world.SESSION_DATES.get(number))

    def date_session(self, session: Session, when) -> None:
        """Puts a session on the calendar, if there is one and the session has a day."""
        calendar = Calendar.objects.first()
        if calendar is None or when is None:
            return
        year, month, day = when
        start = CalendarInstant.objects.get_or_create(
            calendar=calendar,
            year=year,
            month=calendar.months.get(order=month),
            day=day,
        )[0]
        span = CalendarSpan.objects.create(calendar=calendar, start=start)
        CalendarEntry.objects.create(calendar=calendar, span=span, session=session)
