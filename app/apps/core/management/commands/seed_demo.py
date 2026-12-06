"""Fills an empty wiki with a small made-up world, for demos, screenshots and trying things out."""

from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from campaigns.models import Campaign, Session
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
MAP_IMAGE = Path(__file__).resolve().parents[2] / "demo" / "veyra.webp"
MAP_WIDTH, MAP_HEIGHT = 1600, 1100

HOME = """\
Welcome to **Veyra**, a small made-up world to try the wiki with.

- Start with !page:The Isle of Veyra:isle-of-veyra and its map.
- Meet !page:the Lantern Guild:lantern-guild and !page:Maren Ashgrove:maren-ashgrove.
- Read what the taverns say in !page:Veyran History:veyran-history.
"""

WORLD = """\
Veyra is a windswept island at the edge of the charted seas. Fishing villages cling to its
cliffs, and inland the **Whispering Marsh** swallows travellers who leave the old causeway.

## Places

- !page:Salt Hollow:salt-hollow, the only harbor worth the name
- !page:The Whispering Marsh:whispering-marsh, where the lantern-bearers work

## People

The island is looked after by !page:the Lantern Guild:lantern-guild.
"""

# Only when the maps module is on: otherwise the shortcode would show "Map not found".
WORLD_MAP = """
## Map

!map:veyra
"""

SALT_HOLLOW = """\
A harbor town of tarred roofs and crooked piers. Ships rarely stay longer than the tide,
but the tavern keeps a table for anyone carrying a lantern.

*Founded in the first year of the !page:Veyran calendar:veyran-history.*
"""

MARSH = """\
Mist lies on the marsh from dusk to noon. The causeway is marked with iron lanterns that the
!page:Lantern Guild:lantern-guild keeps lit; step off it and the ground forgets you.
"""

HISTORY = """\
Veyra has been settled for three hundred years, and most of what is told about it was first
sung in the taverns of !page:Salt Hollow:salt-hollow.

- **Year 1**: the first lantern is lit on the causeway.
- **Year 112**: the Guild is chartered.
- **Year 300**: today.
"""

GUILD = """\
The Lantern Guild lights the causeway, guides travellers through the marsh and keeps the
island's records. Its hall stands in !page:Salt Hollow:salt-hollow.

Guildmaster: !page:Maren Ashgrove:maren-ashgrove.
"""

MAREN = """\
Maren walked the causeway for twenty years before she was asked to lead the Guild. She still
carries the same dented lantern, and she does not say what is inside it.

:::gm What the lantern holds
The flame is the last piece of the first lantern, lit in year 1. If it ever goes out, the
marsh takes the causeway back. Only the game master knows; the players have to find out.
:::
"""

TOBIAS = """\
A ferryman who knows every tide, and every debt owed on the island. Ask him about the marsh
only if you are prepared to buy a round.
"""

SESSION_ONE = """\
The party arrived in !page:Salt Hollow:salt-hollow on the evening tide and was hired by the
!page:Lantern Guild:lantern-guild to carry a message across the causeway.
"""


class Command(BaseCommand):
    help = "Create a small demo world (pages, tags, a map, a calendar, a campaign). Only on an empty wiki."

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
        geography, history, people = (
            Tag.objects.get_or_create(name=name)[0]
            for name in ("Geography", "History", "People")
        )
        world = NavGroup.objects.get_or_create(name="World", defaults={"order": 1})[0]
        folk = NavGroup.objects.get_or_create(name="Folk", defaults={"order": 2})[0]

        def page(title, slug, content, group, kind, tags=(), parent=None, icon=""):
            created = Page.objects.create(
                title=title,
                slug=slug,
                content_md=content,
                nav_group=group,
                type=kind,
                parent=parent,
                icon=icon,
            )
            created.tags.add(*tags)
            return created

        if not Page.objects.filter(slug="home", parent=None).exists():
            page("Welcome", "home", HOME, world, Page.TYPE_GENERIC)
        veyra = page(
            "The Isle of Veyra",
            "isle-of-veyra",
            WORLD + WORLD_MAP if maps_on else WORLD,
            world,
            Page.TYPE_PLACE,
            [geography],
            icon="fa-solid fa-anchor",
        )
        harbor = page(
            "Salt Hollow",
            "salt-hollow",
            SALT_HOLLOW,
            world,
            Page.TYPE_PLACE,
            [geography],
            veyra,
        )
        marsh = page(
            "The Whispering Marsh",
            "whispering-marsh",
            MARSH,
            world,
            Page.TYPE_PLACE,
            [geography],
            veyra,
        )
        lore = page(
            "Veyran History",
            "veyran-history",
            HISTORY,
            world,
            Page.TYPE_EVENT,
            [history],
        )
        guild = page(
            "The Lantern Guild",
            "lantern-guild",
            GUILD,
            folk,
            Page.TYPE_ORG,
            [people],
            icon="fa-solid fa-lightbulb",
        )
        maren = page(
            "Maren Ashgrove",
            "maren-ashgrove",
            MAREN,
            folk,
            Page.TYPE_PERSON,
            [people],
            guild,
        )
        tobias = page(
            "Old Tobias", "old-tobias", TOBIAS, folk, Page.TYPE_PERSON, [people]
        )

        for source, target, kind in (
            (maren, guild, Relation.Type.MEMBER),
            (guild, harbor, Relation.Type.BELONGS),
            (tobias, marsh, Relation.Type.RELATED),
            (lore, veyra, Relation.Type.RELATED),
        ):
            Relation.objects.create(source=source, target=target, type=kind)

        calendar = Calendar.objects.create(
            name="Veyran calendar",
            weekdays=["Tideday", "Fogday", "Lanternday", "Saltday", "Windday"],
            epoch_label="Year of the Lantern",
        )
        for order, (name, days) in enumerate(
            (
                ("Frostwane", 30),
                ("Thawmoon", 30),
                ("Marshrise", 30),
                ("Brightwater", 30),
                ("Highsun", 30),
                ("Saltharvest", 30),
                ("Mistfall", 30),
                ("Deepnight", 30),
            ),
            start=1,
        ):
            CalendarMonth.objects.create(
                calendar=calendar, order=order, name=name, length_days=days
            )

        if maps_on:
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
            for title, x, y, target, description in (
                ("Salt Hollow", 430, 800, harbor, "The only harbor worth the name."),
                ("The Whispering Marsh", 960, 605, marsh, "Stay on the causeway."),
                (
                    "Guild Hall",
                    1220,
                    430,
                    guild,
                    "Where the island's records are kept.",
                ),
            ):
                MapMarker.objects.create(
                    map=island,
                    title=title,
                    x=x,
                    y=MAP_HEIGHT - y,
                    page=target,
                    description=description,
                )

        def instant(year, month, day):
            return CalendarInstant.objects.get_or_create(
                calendar=calendar,
                year=year,
                month=calendar.months.get(order=month),
                day=day,
            )[0]

        Era.objects.create(
            calendar=calendar,
            name="Age of Lanterns",
            abbrev="AL",
            order=1,
            color="#b7791f",
            start=instant(1, 1, 1),
        )
        for title, when, target in (
            ("The first lantern is lit on the causeway", (1, 3, 4), None),
            ("The Lantern Guild is chartered", (112, 6, 12), None),
            ("Veyra today", (300, 2, 18), lore),
        ):
            moment = instant(*when)
            span = CalendarSpan.objects.create(calendar=calendar, start=moment)
            CalendarEntry.objects.create(
                calendar=calendar, span=span, title=title, page=target
            )

        campaign = Campaign.objects.create(
            title="The Lantern Road",
            description="A first campaign on Veyra: carry a message across the causeway.",
        )
        session = Session.objects.create(
            campaign=campaign,
            number=1,
            title="Arrival at Salt Hollow",
            content_md=SESSION_ONE,
        )
        session.entities.add(harbor, guild)

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo world created: {Page.objects.count()} pages, 1 map, 1 calendar, 1 campaign."
            )
        )
