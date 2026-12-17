"""Veyra, the demo world: about a hundred pages, a calendar, a campaign and a map.

The island is in the year 300 of the Age of Lanterns. Settlers from Corvane landed in year 1; the
marsh that fills the middle of the island "whispers" and drowns whoever strays at night, and only
the light of lanterns lit from the first flame keeps it quiet. The Lantern Guild keeps those
lanterns along the causeway. For three years they have been burning low (the Dimming): that is
where the campaign starts.

Everything here is read by ``seed_demo``. Links between pages use ``[[Title]]``; a test checks that
each one finds its page. Pages are listed parents first.
"""

WORLD, FOLK, LORE, BESTIARY = "World", "Folk", "Lore", "Bestiary"
GROUPS = ((WORLD, 1), (FOLK, 2), (LORE, 3), (BESTIARY, 4))

GEOGRAPHY, HISTORY, PEOPLE = "Geography", "History", "People"
RELIGION, MAGIC, TRADE, CREATURES = "Religion", "Magic", "Trade", "Creatures"
TAGS = (GEOGRAPHY, HISTORY, PEOPLE, RELIGION, MAGIC, TRADE, CREATURES)

# Only when the maps module is on: otherwise the shortcode would show "Map not found".
WORLD_MAP = """
## Map

!map:veyra
"""

# Pages that are not established facts: slug -> certainty (the others are confirmed)
CERTAINTY = {
    "rumours-of-salt-hollow": "rumour",
    "the-slate-wyrm": "speculative",
}

# (slug, title, group, type, parent slug, tags, icon, text)
PAGES = [
    # ---- World -------------------------------------------------------------------------------
    (
        "home",
        "Welcome",
        WORLD,
        "generic",
        None,
        (),
        "",
        """\
Welcome to **Veyra**, a small made-up world to try the wiki with.

- Start with [[The Isle of Veyra]] and its map.
- Meet [[The Lantern Guild|the Lantern Guild]] and [[Maren Ashgrove]].
- Read what the taverns say in [[Veyran History]].
- Follow the campaign: the lanterns of the causeway are going dark ([[The Dimming]]).
""",
    ),
    (
        "isle-of-veyra",
        "The Isle of Veyra",
        WORLD,
        "place",
        None,
        (GEOGRAPHY,),
        "fa-solid fa-anchor",
        """\
Veyra is a windswept island at the edge of [[The Charted Seas]], three days of sail from
[[Corvane]]. Fishing villages cling to its cliffs, and inland the **Whispering Marsh** swallows
travellers who leave the old causeway.

## Places

- [[Salt Hollow]], the only harbor worth the name, on the south-west shore
- [[The Whispering Marsh]], crossed by [[The Causeway]] that the lantern-bearers keep
- [[Lanternhold]], the hall of the Guild, where the causeway ends
- [[The Greyspire Mountains]] and [[The Hollowwood]] in the north-west
- Off the coast: [[Widow's Rock]] and [[The Farholms]]

## People

The island is looked after by [[The Lantern Guild|the Lantern Guild]] and governed, as far as it
lets itself be, by [[The Hollow Council]]. About two thousand people live here, most of them in
Salt Hollow.
""",
    ),
    (
        "salt-hollow",
        "Salt Hollow",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "",
        """\
A harbor town of tarred roofs and crooked piers. Ships rarely stay longer than the tide,
but [[The Lantern and Anchor]] keeps a table for anyone carrying a lantern.

*Founded in the first year of the [[Veyran History|Veyran calendar]], on the beach of
[[The Landing]].*

## Quarters

- [[The Net Market]] on the waterfront, and [[The Breakwater]] that shelters it
- [[The Saltworks]] on the flats south of the town
- [[Chapel of the Tide]] above the harbor
- [[The Counting House]] of the Guild

The town is run by [[The Hollow Council]] and kept in order, more or less, by
[[The Harbor Watch]].
""",
    ),
    (
        "the-net-market",
        "The Net Market",
        WORLD,
        "place",
        "salt-hollow",
        (GEOGRAPHY, TRADE),
        "",
        """\
Every morning the boats of [[The Herring Fleet]] unload here, between drying nets and barrels of
salt from [[The Saltworks]]. Anything sold on Veyra is sold here first, including what
[[The Black Wick]] would rather not see weighed.

Market law is simple: a fish caught before dawn is sold before noon.
""",
    ),
    (
        "the-saltworks",
        "The Saltworks",
        WORLD,
        "place",
        "salt-hollow",
        (GEOGRAPHY, TRADE),
        "",
        """\
Shallow pans dug into the flats south of [[Salt Hollow]], and the long sheds where the brine is
boiled down over charcoal from [[The Hollowwood]]. They belong to [[The Saltwrights]].

Behind the sheds, a single furnace makes [[Saltglass]], the clear glass of every lantern on the
causeway. See [[Saltmaking]] for how the salt is made.
""",
    ),
    (
        "the-lantern-and-anchor",
        "The Lantern and Anchor",
        WORLD,
        "place",
        "salt-hollow",
        (GEOGRAPHY,),
        "fa-solid fa-beer-mug-empty",
        """\
The inn of [[Widow Hesper]], at the top of the harbor steps. Its long table is kept free for
lantern-bearers: anyone carrying a lit lantern eats first and pays last. The songs gathered in
[[The Old Songs]] were mostly first sung here.

:::gm Under the cellar
A tunnel runs from the cellar to the shore under [[The Breakwater]]. Hesper knows; she lets
[[The Black Wick]] use it in exchange for news of her husband's boat, lost ten years ago.
:::
""",
    ),
    (
        "chapel-of-the-tide",
        "Chapel of the Tide",
        WORLD,
        "place",
        "salt-hollow",
        (GEOGRAPHY, RELIGION),
        "",
        """\
A whitewashed chapel above the harbor, built after the first one, [[The Sunken Chapel]], was
lost in [[The Drowning Winter]]. [[The Order of the Tide]] keeps it; [[Mother Ysolde]] reads the
tides from its tower every dawn.

The dead of Salt Hollow are blessed here before their [[Burial at Sea]].
""",
    ),
    (
        "the-breakwater",
        "The Breakwater",
        WORLD,
        "place",
        "salt-hollow",
        (GEOGRAPHY,),
        "",
        """\
A wall of black stones that shelters the harbor of [[Salt Hollow]] from the westerly gales. It
was finished after [[The Salt War]], and the peace that ended the war was signed on its last
stone: [[The Treaty of the Breakwater]].
""",
    ),
    (
        "the-counting-house",
        "The Counting House",
        WORLD,
        "place",
        "salt-hollow",
        (GEOGRAPHY, TRADE),
        "",
        """\
The office of [[The Lantern Guild]] in [[Salt Hollow]]. Here the Guild buys
[[Marshlight Oil]], pays its bearers, and sells passage across the marsh. The ledgers go to
[[The Guild Archive]] at the end of each season.
""",
    ),
    (
        "whispering-marsh",
        "The Whispering Marsh",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "",
        """\
Mist lies on the marsh from dusk to noon. The causeway is marked with iron lanterns that the
[[The Lantern Guild|Lantern Guild]] keeps lit; step off it and the ground forgets you.

At night the reeds whisper. Most people say it is the wind; [[The Reedfolk]] say it is
[[The Listener]], and that it knows your name.

## Along the causeway

- [[The Causeway]] and its three great lanterns
- [[Reedwater]], the village on stilts
- [[The Sunken Chapel]], drowned in [[The Drowning Winter]]

Beware of [[Mirelights]], [[Fenhounds]] and the [[Whisper Eels]] of the deep pools.
""",
    ),
    (
        "the-causeway",
        "The Causeway",
        WORLD,
        "place",
        "whispering-marsh",
        (GEOGRAPHY,),
        "fa-solid fa-road",
        """\
A raised road of stone and old timber across [[The Whispering Marsh]], from
[[Salt Hollow]] to [[Lanternhold]]: a day's walk in good weather. Iron lanterns stand every
hundred paces, and three great ones mark the way: [[The Ferrylight]], [[The Midway Lantern]] and
[[The Last Lantern]].

No one crosses after dark without a bearer of [[The Lantern Guild]]: that is
[[Causeway Law]].
""",
    ),
    (
        "the-ferrylight",
        "The Ferrylight",
        WORLD,
        "place",
        "the-causeway",
        (GEOGRAPHY,),
        "",
        """\
The first great lantern, where the marsh begins. A ferry once crossed a channel here, before
the causeway was built; the channel silted up, the name stayed. [[Petra Holm]] learned her trade
on this stretch.
""",
    ),
    (
        "the-midway-lantern",
        "The Midway Lantern",
        WORLD,
        "place",
        "the-causeway",
        (GEOGRAPHY,),
        "",
        """\
The tallest lantern of [[The Causeway]], halfway across, within sight of [[Reedwater]]. Its
keeper lives in the little stone house at its foot. [[Aldous Ashgrove]] kept it for thirty
years.

It was the first to go dark in [[The Dimming]].
""",
    ),
    (
        "the-last-lantern",
        "The Last Lantern",
        WORLD,
        "place",
        "the-causeway",
        (GEOGRAPHY,),
        "",
        """\
The lantern at the gate of [[Lanternhold]]. Travellers who reach it touch its post for luck;
the iron is worn bright at the height of a hand.
""",
    ),
    (
        "reedwater",
        "Reedwater",
        WORLD,
        "place",
        "whispering-marsh",
        (GEOGRAPHY,),
        "",
        """\
A village of [[The Reedfolk]] built on stilts in the middle of the marsh, an hour's punt from
[[The Midway Lantern]]. They catch [[Whisper Eels]] and render them into [[Marshlight Oil]],
which they sell to the Guild.

Each spring the village hosts [[The Fen Moot]].
""",
    ),
    (
        "the-sunken-chapel",
        "The Sunken Chapel",
        WORLD,
        "place",
        "whispering-marsh",
        (GEOGRAPHY, RELIGION),
        "",
        """\
The first chapel of [[The Order of the Tide]], built on an island of the marsh in year 20. In
[[The Drowning Winter]] the water rose and never went down; at low water you can still see the
tip of its bell tower.

:::gm What sleeps in the nave
The chapel was built over the place where [[The Listener]] is strongest. The priests of year 20
knew it and hoped to quiet it with prayer; it did not work.
:::
""",
    ),
    (
        "lanternhold",
        "Lanternhold",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "fa-solid fa-house-flag",
        """\
The hall of [[The Lantern Guild]], a fortified house where [[The Causeway]] ends on the dry
eastern shore. It holds the dormitory of the Wicks, the workshop where [[Iron Lanterns]] are
mended, and [[The Guild Archive]].

[[Maren Ashgrove]] lives in the tower room.
""",
    ),
    (
        "the-guild-archive",
        "The Guild Archive",
        WORLD,
        "place",
        "lanternhold",
        (HISTORY,),
        "",
        """\
Three cellars of ledgers, charts and letters: every crossing of the causeway since
[[The Chartering]] is written down here. [[Elias Venn]] keeps it, and lets no one take a page
out. [[The Causeway Charts]] and [[The Guild Charter]] are kept in the last cellar.
""",
    ),
    (
        "the-greyspire-mountains",
        "The Greyspire Mountains",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "fa-solid fa-mountain",
        """\
Four bare peaks in the north-west of the island, the highest being [[Greyspire]]. Their slate
roofs half of [[Salt Hollow]]; the rest of the town makes do with tar.

- [[Windgap Pass]], the only road to the north shore
- [[The Slate Quarries]]
- [[Corin's Cave]]
""",
    ),
    (
        "greyspire",
        "Greyspire",
        WORLD,
        "place",
        "the-greyspire-mountains",
        (GEOGRAPHY,),
        "",
        """\
The highest peak of Veyra. On a clear day you can see [[Corvane]] from the top, or so the
shepherds say. Nobody has seen [[The Slate Wyrm]] there, but everybody knows someone who has.
""",
    ),
    (
        "windgap-pass",
        "Windgap Pass",
        WORLD,
        "place",
        "the-greyspire-mountains",
        (GEOGRAPHY,),
        "",
        """\
A pass between two peaks of [[The Greyspire Mountains]], always windy, often closed by snow from
Mistfall to Thawmoon. Shepherds take it to the north shore; smugglers of [[The Black Wick]] take
it when the coast road is watched.
""",
    ),
    (
        "the-slate-quarries",
        "The Slate Quarries",
        WORLD,
        "place",
        "the-greyspire-mountains",
        (GEOGRAPHY, TRADE),
        "",
        """\
Terraces cut into the foot of [[Greyspire]]. The quarrymen sell slate to [[Salt Hollow]] and
to [[The Corvane Trading Company]], and they hold that the deepest gallery hums at night.
""",
    ),
    (
        "corins-cave",
        "Corin's Cave",
        WORLD,
        "place",
        "the-greyspire-mountains",
        (GEOGRAPHY,),
        "",
        """\
A dry cave above [[Windgap Pass]] where [[Corin the Quiet]] has lived alone since he left the
Guild. A lantern always burns at its mouth, and he does not let it go out.
""",
    ),
    (
        "the-hollowwood",
        "The Hollowwood",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "fa-solid fa-tree",
        """\
The only forest of Veyra, a tangle of oak and holly between [[The Greyspire Mountains]] and
[[Salt Hollow]]. Its wood feeds the pans of [[The Saltworks]] through
[[The Charcoal Camps]]; its heart is [[Mother Oak]].
""",
    ),
    (
        "mother-oak",
        "Mother Oak",
        WORLD,
        "place",
        "the-hollowwood",
        (GEOGRAPHY, RELIGION),
        "",
        """\
A hollow oak so old that six people can stand inside it. [[The Reedfolk]] leave offerings here
before [[The Fen Moot]]; [[The Order of the Tide]] pretends not to know.
""",
    ),
    (
        "the-charcoal-camps",
        "The Charcoal Camps",
        WORLD,
        "place",
        "the-hollowwood",
        (GEOGRAPHY, TRADE),
        "",
        """\
Clearings in [[The Hollowwood]] where charcoal is burnt in turf-covered mounds for
[[The Saltworks]]. The smoke hides a great deal.

:::gm The empty camp
The northernmost camp has not burnt charcoal for a year. [[The Black Wick]] uses it to cut
[[Marshlight Oil]] with fish oil before selling it back to the Guild.
:::
""",
    ),
    (
        "widows-rock",
        "Widow's Rock",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "",
        """\
A rocky islet off [[Salt Hollow]], named for the widows who watched from it during
[[The Drowning Winter]]. It carries [[The Widow's Light]], and the reef around it has taken more
ships than any storm, [[The Wreck of the Corvane Star|the Corvane Star]] among them.

[[Old Tobias]] rows there twice a week: [[The Widow's Ferry]].
""",
    ),
    (
        "the-widows-light",
        "The Widow's Light",
        WORLD,
        "place",
        "widows-rock",
        (GEOGRAPHY, RELIGION),
        "fa-solid fa-tower-observation",
        """\
A lighthouse built in year 270, two years after [[The Wreck of the Corvane Star]], so that no
false light could be taken for the harbor again. [[Sister Rowan]] keeps it.
""",
    ),
    (
        "the-widows-ferry",
        "The Widow's Ferry",
        WORLD,
        "place",
        "widows-rock",
        (GEOGRAPHY,),
        "",
        """\
The boat of [[Old Tobias]] between the last pier of [[Salt Hollow]] and [[Widow's Rock]]: oil
and bread for [[Sister Rowan]] on the way out, gossip on the way back.
""",
    ),
    (
        "the-farholms",
        "The Farholms",
        WORLD,
        "place",
        "isle-of-veyra",
        (GEOGRAPHY,),
        "",
        """\
Two islets off the north-east shore, Great and Little Farholm, grazed by half-wild sheep. The
best herring grounds of [[The Herring Fleet]] lie between them.
""",
    ),
    (
        "corvane",
        "Corvane",
        WORLD,
        "place",
        None,
        (GEOGRAPHY,),
        "fa-solid fa-crown",
        """\
The kingdom on the mainland, across [[The Charted Seas]], that the settlers of
[[The Landing]] left three hundred years ago. It still sends ships, merchants and tax
collectors, mostly through [[The Corvane Trading Company]].
""",
    ),
    (
        "the-charted-seas",
        "The Charted Seas",
        WORLD,
        "place",
        None,
        (GEOGRAPHY,),
        "fa-solid fa-water",
        """\
The waters between [[Corvane]] and [[The Isle of Veyra]], charted as far as Veyra and no
further. What lies west of the island is left blank on every map.
""",
    ),
    # ---- Folk --------------------------------------------------------------------------------
    (
        "lantern-guild",
        "The Lantern Guild",
        FOLK,
        "org",
        None,
        (PEOPLE,),
        "fa-solid fa-lightbulb",
        """\
The Lantern Guild lights the causeway, guides travellers through the marsh and keeps the
island's records. Its hall, [[Lanternhold]], stands where the causeway ends, and it keeps
[[The Counting House]] in [[Salt Hollow]].

Guildmaster: [[Maren Ashgrove]]. Founded by [[The Chartering]] in year 112; see
[[Ranks of the Guild]], [[The Lamplighters' Oath]] and
[[Guildmasters of the Lantern Guild]].
""",
    ),
    (
        "maren-ashgrove",
        "Maren Ashgrove",
        FOLK,
        "person",
        "lantern-guild",
        (PEOPLE,),
        "",
        """\
Maren walked the causeway for twenty years before she was asked to lead the Guild. She still
carries the same dented lantern, and she does not say what is inside it.

Daughter of [[Aldous Ashgrove]], Guildmaster since year 290. She has not slept a full night
since [[The Dimming]] began.

:::gm What the lantern holds
The flame is the last piece of [[The First Lantern]], lit in year 1. If it ever goes out, the
marsh takes the causeway back. Only the game master knows; the players have to find out.
:::
""",
    ),
    (
        "elias-venn",
        "Elias Venn",
        FOLK,
        "person",
        "lantern-guild",
        (PEOPLE,),
        "",
        """\
Keeper of [[The Guild Archive]], a thin man with ink to the elbows. He can tell you who crossed
the causeway on any night of the last hundred years, and he has started to notice that the oil
bought by [[The Counting House]] burns faster than it should.
""",
    ),
    (
        "petra-holm",
        "Petra Holm",
        FOLK,
        "person",
        "lantern-guild",
        (PEOPLE,),
        "",
        """\
A Wick of sixteen, the youngest bearer allowed on the causeway at night. Quick, curious and
fond of the party; friend of [[Ilse Cobb]]. She walks the stretch of [[The Ferrylight]].
""",
    ),
    (
        "ranks-of-the-guild",
        "Ranks of the Guild",
        FOLK,
        "generic",
        "lantern-guild",
        (PEOPLE,),
        "",
        """\
- **Wicks**: apprentices. They clean glass, trim wicks and carry oil.
- **Bearers**: they walk [[The Causeway]] with travellers, by day and by night.
- **Keepers**: each keeps one of the great lanterns, or [[The Guild Archive]].
- **Guildmaster**: elected by the Keepers for life (see
  [[Guildmasters of the Lantern Guild]]).

Every rank swears [[The Lamplighters' Oath]].
""",
    ),
    (
        "the-lamplighters-oath",
        "The Lamplighters' Oath",
        FOLK,
        "generic",
        "lantern-guild",
        (PEOPLE,),
        "",
        """\
> I will keep the light and walk the road.
> I will not leave the causeway, nor leave anyone on it.
> What the marsh says, I will not answer.

Sworn at [[The Last Lantern]] on the night a Wick becomes a Bearer. Those who break it are cast
out; some of them founded [[The Black Wick]].
""",
    ),
    (
        "guildmasters-of-the-lantern-guild",
        "Guildmasters of the Lantern Guild",
        FOLK,
        "generic",
        "lantern-guild",
        (HISTORY,),
        "",
        """\
| Years | Guildmaster |
|---|---|
| 112-139 | [[Teodor Brand]] |
| 139-288 | eleven others, whose portraits hang in [[Lanternhold]] |
| 290- | [[Maren Ashgrove]] |

The two years without a Guildmaster (288-290) are remembered as a quarrel nobody wants to
explain.
""",
    ),
    (
        "old-tobias",
        "Old Tobias",
        FOLK,
        "person",
        None,
        (PEOPLE,),
        "",
        """\
A ferryman who knows every tide, and every debt owed on the island. Ask him about the marsh
only if you are prepared to buy a round. He runs [[The Widow's Ferry]] and drinks at
[[The Lantern and Anchor]].
""",
    ),
    (
        "the-saltwrights",
        "The Saltwrights",
        FOLK,
        "org",
        None,
        (PEOPLE, TRADE),
        "fa-solid fa-scale-balanced",
        """\
The company that owns [[The Saltworks]], and the richest family business on the island. Led by
[[Harlan Cobb]]. They fought the Guild in [[The Salt War]] and have been polite to it ever
since, which is not the same as friendly.
""",
    ),
    (
        "harlan-cobb",
        "Harlan Cobb",
        FOLK,
        "person",
        "the-saltwrights",
        (PEOPLE,),
        "",
        """\
Master of [[The Saltwrights]], a broad man with a broader laugh. He sits on
[[The Hollow Council]] and sells [[Saltglass]] to the Guild at a price he calls friendly.
Father of [[Ilse Cobb]].
""",
    ),
    (
        "ilse-cobb",
        "Ilse Cobb",
        FOLK,
        "person",
        "the-saltwrights",
        (PEOPLE,),
        "",
        """\
The daughter of [[Harlan Cobb]], who would rather carry a lantern than count salt. She sneaks
out to walk the causeway with [[Petra Holm]].
""",
    ),
    (
        "order-of-the-tide",
        "The Order of the Tide",
        FOLK,
        "org",
        None,
        (PEOPLE, RELIGION),
        "fa-solid fa-water",
        """\
The priests of [[The Tide Mother]]. They keep [[Chapel of the Tide]] and
[[The Widow's Light]], bless the boats, bury the dead at sea, and practise
[[Tide-Reading]]. Led by [[Mother Ysolde]].
""",
    ),
    (
        "mother-ysolde",
        "Mother Ysolde",
        FOLK,
        "person",
        "order-of-the-tide",
        (PEOPLE, RELIGION),
        "",
        """\
The high priestess of [[The Order of the Tide]], seventy years old and sharper than the
Council would like. She has read a strange tide for three years running, and she ties it to
[[The Dimming]].
""",
    ),
    (
        "brother-anselm",
        "Brother Anselm",
        FOLK,
        "person",
        "order-of-the-tide",
        (PEOPLE, RELIGION),
        "",
        """\
A young priest of [[Chapel of the Tide]], better at mending nets than at sermons. He tends the
sick of the harbor as his order did in [[The Fever Year]].
""",
    ),
    (
        "sister-rowan",
        "Sister Rowan",
        FOLK,
        "person",
        "order-of-the-tide",
        (PEOPLE, RELIGION),
        "",
        """\
Keeper of [[The Widow's Light]] since it was lit. She saw the lights that drowned
[[The Wreck of the Corvane Star|the Corvane Star]] and swears they came from the shore, not
from the sea.
""",
    ),
    (
        "the-harbor-watch",
        "The Harbor Watch",
        FOLK,
        "org",
        None,
        (PEOPLE,),
        "fa-solid fa-shield-halved",
        """\
A dozen constables paid by [[The Hollow Council]] to keep the peace in [[Salt Hollow]], under
[[Bram Tull]]. They do not go into the marsh, and they do not go into the cellars of
[[The Lantern and Anchor]] either.
""",
    ),
    (
        "bram-tull",
        "Bram Tull",
        FOLK,
        "person",
        "the-harbor-watch",
        (PEOPLE,),
        "",
        """\
Sergeant of [[The Harbor Watch]], honest, tired and underpaid. He has been after
[[Jory Flint]] for six years and has never caught him with anything in his hands.
""",
    ),
    (
        "the-hollow-council",
        "The Hollow Council",
        FOLK,
        "org",
        None,
        (PEOPLE,),
        "fa-solid fa-landmark",
        """\
Seven seats that govern [[Salt Hollow]] and, on paper, the island: the Reeve
([[Dagny Marlowe]]), the master of [[The Saltwrights]], the Guildmaster of
[[The Lantern Guild]], a priest of [[The Order of the Tide]], two skippers of
[[The Herring Fleet]] and a speaker of [[The Reedfolk]], whose seat is usually empty.
""",
    ),
    (
        "dagny-marlowe",
        "Dagny Marlowe",
        FOLK,
        "person",
        "the-hollow-council",
        (PEOPLE,),
        "",
        """\
The Reeve of [[Salt Hollow]], who chairs [[The Hollow Council]]. Careful, ambitious, and on good
terms with [[Odile Varn]]: she would like Veyra to matter more to [[Corvane]].
""",
    ),
    (
        "the-reedfolk",
        "The Reedfolk",
        FOLK,
        "faction",
        None,
        (PEOPLE,),
        "fa-solid fa-feather",
        """\
Descendants of the settlers who did not stay on the shore. They live in
[[Reedwater]] and on the islands of the marsh, speak with [[Reed-Speech]], and say they have
listened to [[The Listener]] for three hundred years without once answering it.

They sell [[Marshlight Oil]] to the Guild. Their speaker is [[Nessa of the Reeds]].
""",
    ),
    (
        "nessa-of-the-reeds",
        "Nessa of the Reeds",
        FOLK,
        "person",
        "the-reedfolk",
        (PEOPLE,),
        "",
        """\
Speaker of [[The Reedfolk]] at [[The Fen Moot]], and the one person on the island who is not
afraid of [[Maren Ashgrove]]. She has noticed that the oil comes back to Reedwater thinner than
it left.
""",
    ),
    (
        "corvane-trading-company",
        "The Corvane Trading Company",
        FOLK,
        "org",
        None,
        (PEOPLE, TRADE),
        "fa-solid fa-ship",
        """\
Merchants of [[Corvane]] with a warehouse on the quay of [[Salt Hollow]]. They buy salt,
[[Saltglass]] and slate, and sell everything else. Their factor here is [[Odile Varn]].
""",
    ),
    (
        "odile-varn",
        "Odile Varn",
        FOLK,
        "person",
        "corvane-trading-company",
        (PEOPLE,),
        "",
        """\
Factor of [[The Corvane Trading Company]] on Veyra, polite and patient. Her brother was the
mate of [[The Wreck of the Corvane Star|the Corvane Star]].

:::gm Why she came
Odile asked for this post to find out who lit the false lights of year 268. She suspects
[[The Black Wick]], and she is right.
:::
""",
    ),
    (
        "the-black-wick",
        "The Black Wick",
        FOLK,
        "faction",
        None,
        (PEOPLE,),
        "fa-solid fa-mask",
        """\
Bearers cast out of the Guild for breaking [[The Lamplighters' Oath]], and the smugglers who
joined them. They know the marsh almost as well as the Guild, and they move goods where the
Guild does not look. Their leader is said to be [[Jory Flint]].

:::gm What they are doing
They lit the [[False Lanterns]] that wrecked the Corvane Star. Now they water down the
[[Marshlight Oil]] they resell to the Guild: the weaker the light, the more the causeway
needs them. They do not know that it feeds [[The Dimming]].
:::
""",
    ),
    (
        "jory-flint",
        "Jory Flint",
        FOLK,
        "person",
        "the-black-wick",
        (PEOPLE,),
        "",
        """\
A former Bearer with a burnt hand and a charming smile, cast out of the Guild in year 285.
Officially a net mender. [[Bram Tull]] does not believe it for a moment.
""",
    ),
    (
        "widow-hesper",
        "Widow Hesper",
        FOLK,
        "person",
        None,
        (PEOPLE,),
        "",
        """\
Keeper of [[The Lantern and Anchor]]. Her husband sailed with [[The Herring Fleet]] and did
not come back from a storm in year 290. She feeds the bearers for free and asks for news in
return.
""",
    ),
    (
        "corin-the-quiet",
        "Corin the Quiet",
        FOLK,
        "person",
        None,
        (PEOPLE,),
        "",
        """\
A Keeper who left [[The Lantern Guild]] in the year Maren was elected and went to live in
[[Corin's Cave]]. He says the marsh can be heard from the mountains, if you are quiet enough.

:::gm What Corin knows
Corin wanted the Guild to tell the island about [[The First Lantern]] and its last flame;
[[Maren Ashgrove]] refused. That was the quarrel of 288-290.
:::
""",
    ),
    (
        "aldous-ashgrove",
        "Aldous Ashgrove",
        FOLK,
        "person",
        None,
        (PEOPLE, HISTORY),
        "",
        """\
Keeper of [[The Midway Lantern]] for thirty years and father of [[Maren Ashgrove]]. Lost on the
causeway in Mistfall of year 281, on a night when, people say, he answered the marsh.
""",
    ),
    (
        "ilvane-the-lightbearer",
        "Ilvane the Lightbearer",
        FOLK,
        "person",
        None,
        (PEOPLE, HISTORY),
        "",
        """\
The settler who lit [[The First Lantern]] in year 1, at the edge of the marsh, and walked into
the mist with it until she came out on the other side. Every flame of the causeway descends from
hers. See [[The First Lighting]].
""",
    ),
    (
        "teodor-brand",
        "Teodor Brand",
        FOLK,
        "person",
        None,
        (PEOPLE, HISTORY),
        "",
        """\
First Guildmaster of [[The Lantern Guild]], from [[The Chartering]] in year 112 until his death
in 139. He had [[Lanternhold]] built and began [[The Guild Archive]].
""",
    ),
    (
        "the-herring-fleet",
        "The Herring Fleet",
        FOLK,
        "org",
        None,
        (PEOPLE, TRADE),
        "fa-solid fa-fish",
        """\
Forty boats out of [[Salt Hollow]] that fish the grounds around [[The Farholms]] from
Brightwater to Saltharvest. Their skippers hold two seats on [[The Hollow Council]]; the
loudest is [[Mael Dunn]].
""",
    ),
    (
        "mael-dunn",
        "Mael Dunn",
        FOLK,
        "person",
        "the-herring-fleet",
        (PEOPLE,),
        "",
        """\
Skipper of the *Grey Kittiwake* and of half the opinions of [[The Herring Fleet]]. He wants the
Guild to light the coast as well as the causeway, and he will say so at every Council.
""",
    ),
    # ---- Lore --------------------------------------------------------------------------------
    (
        "veyran-history",
        "Veyran History",
        LORE,
        "event",
        None,
        (HISTORY,),
        "fa-solid fa-scroll",
        """\
Veyra has been settled for three hundred years, and most of what is told about it was first
sung in the taverns of [[Salt Hollow]] (see [[The Old Songs]]).

- **Year 1**: [[The Landing]], then [[The First Lighting]] on the causeway.
- **Year 57**: [[The Drowning Winter]].
- **Year 112**: the Guild is chartered ([[The Chartering]]).
- **Years 180-183**: [[The Salt War]], ended by [[The Treaty of the Breakwater]].
- **Year 231**: [[The Fever Year]].
- **Year 268**: [[The Wreck of the Corvane Star]].
- **Year 297**: [[The Dimming]] begins.
- **Year 300**: today.

Dates follow [[The Veyran Calendar]].
""",
    ),
    (
        "the-landing",
        "The Landing",
        LORE,
        "event",
        "veyran-history",
        (HISTORY,),
        "",
        """\
In Thawmoon of year 1, three ships from [[Corvane]] beached on the shore where
[[Salt Hollow]] now stands. Nobody agrees on why they left; the songs say a debt, a king and a
prophecy, in varying order.
""",
    ),
    (
        "the-first-lighting",
        "The First Lighting",
        LORE,
        "event",
        "veyran-history",
        (HISTORY, MAGIC),
        "",
        """\
Marshrise 4, year 1. Six settlers had already been lost in the marsh when
[[Ilvane the Lightbearer]] lit [[The First Lantern]] and walked into the mist. The whispering
stopped around her light. She came back at dawn and set the first post of
[[The Causeway]]. Every year on that day, the Guild renews its oath.
""",
    ),
    (
        "the-drowning-winter",
        "The Drowning Winter",
        LORE,
        "event",
        "veyran-history",
        (HISTORY,),
        "",
        """\
The winter of year 57, when the sea rose over the marsh for two months. [[The Sunken Chapel]]
was lost, half the causeway with it, and [[Widow's Rock]] got its name. The First Lantern was
said to be broken that winter.
""",
    ),
    (
        "the-chartering",
        "The Chartering",
        LORE,
        "event",
        "veyran-history",
        (HISTORY,),
        "",
        """\
Saltharvest 12, year 112: the bearers who had kept the causeway lit for a century, unpaid and
unthanked, were made a guild by the Council of [[Salt Hollow]]. [[Teodor Brand]] was its first
Guildmaster. The original document is [[The Guild Charter]].
""",
    ),
    (
        "the-salt-war",
        "The Salt War",
        LORE,
        "event",
        "veyran-history",
        (HISTORY, TRADE),
        "",
        """\
Three years (180-183) of burnt sheds and broken lanterns between [[The Saltwrights]] and
[[The Lantern Guild]], over who could cut peat at the edge of the marsh. Few died; many were
ruined. It ended with [[The Treaty of the Breakwater]].

## Who tells it

:::pov [[The Lantern Guild]]
The Saltwrights burnt the first shed, and the Guild only defended the causeway it had lit for a
hundred years.
:::

:::pov [[The Saltwrights]] | rumour
The Guild lit its lanterns only along the peat it wanted for itself, and its own lamplighters
set the first fire.
:::

:::pov Old songs | speculative
Neither: a fen-hound broke loose in a shed, and both sides needed someone to blame.
:::

:::pov The game master's version | gm
The first shed was burnt by [[The Black Wick]], who had been paid by a third party to start the
war. Nobody has found out yet.
:::
""",
    ),
    (
        "the-treaty-of-the-breakwater",
        "The Treaty of the Breakwater",
        LORE,
        "event",
        "the-salt-war",
        (HISTORY,),
        "",
        """\
Signed in Highsun of year 183 on the last stone of [[The Breakwater]]. The marsh belongs to no
one, the causeway to [[The Lantern Guild]], the flats to [[The Saltwrights]], and every lantern
glass is to be bought from the Saltworks: the origin of the Guild's dependence on
[[Saltglass]].
""",
    ),
    (
        "the-fever-year",
        "The Fever Year",
        LORE,
        "event",
        "veyran-history",
        (HISTORY,),
        "",
        """\
Year 231, when a marsh fever killed one islander in ten. [[The Order of the Tide]] nursed the
sick and earned the respect it still has; [[The Reedfolk]], who did not fall ill, were blamed
for it, and have not forgotten.
""",
    ),
    (
        "the-wreck-of-the-corvane-star",
        "The Wreck of the Corvane Star",
        LORE,
        "event",
        "veyran-history",
        (HISTORY,),
        "",
        """\
Mistfall 14, year 268. A merchant ship of [[Corvane]], loaded with silver, took a light on the
shore for the harbor and broke on the reef of [[Widow's Rock]]. Eleven drowned; the silver was
never found. [[The Widow's Light]] was built two years later.
""",
    ),
    (
        "the-dimming",
        "The Dimming",
        LORE,
        "event",
        "veyran-history",
        (HISTORY, MAGIC),
        "",
        """\
Since Mistfall of year 297, the lanterns of [[The Causeway]] burn lower each season, whatever
oil, wick or glass they are given. [[The Midway Lantern]] went dark twice last winter, and the
whispering of the marsh grows louder. [[The Lantern Guild]] says it has the matter in hand.

:::gm Two causes
[[The Black Wick]] waters down the [[Marshlight Oil]]; that is the part the players can find
and stop. But the flame kept by [[Maren Ashgrove]] is also failing after three hundred years,
and [[Lanternlight]] only holds as long as it does.
:::
""",
    ),
    (
        "the-tide-mother",
        "The Tide Mother",
        LORE,
        "power",
        None,
        (RELIGION,),
        "fa-solid fa-moon",
        """\
The goddess of [[The Order of the Tide]]: she gives and takes back, as the sea does. Prayers
to her are spoken at low water, and the dead are returned to her by [[Burial at Sea]].
""",
    ),
    (
        "lanternlight",
        "Lanternlight",
        LORE,
        "power",
        None,
        (MAGIC,),
        "fa-solid fa-fire",
        """\
The light of a flame lit, flame to flame, from [[The First Lantern]]. Within its circle the
marsh is silent and the ground holds; [[Mirelights]] fade and [[Fenhounds]] keep their
distance. Any other fire is only fire.

That is why a lantern of the causeway must never go out: it can only be lit again from another
one.
""",
    ),
    (
        "tide-reading",
        "Tide-Reading",
        LORE,
        "power",
        None,
        (MAGIC, RELIGION),
        "",
        """\
The art of the priests of [[The Order of the Tide]]: reading in the height and hour of each tide
the storms to come, the shoals of herring, and, the old ones say, the mood of the marsh.
""",
    ),
    (
        "reed-speech",
        "Reed-Speech",
        LORE,
        "power",
        None,
        (MAGIC,),
        "",
        """\
The whistled language of [[The Reedfolk]], which carries across the marsh further than a voice.
They say it was learnt from the whispering itself, and that is why they never use it at night.
""",
    ),
    (
        "marshlight-oil",
        "Marshlight Oil",
        LORE,
        "item",
        None,
        (TRADE,),
        "fa-solid fa-droplet",
        """\
The pale oil that burns in every lantern of the causeway, rendered from [[Whisper Eels]] by
[[The Reedfolk]] and bought by [[The Counting House]]. It burns long, clean and almost without
smoke. A barrel lasts a great lantern one month.
""",
    ),
    (
        "iron-lanterns",
        "Iron Lanterns",
        LORE,
        "tech",
        None,
        (TRADE,),
        "",
        """\
The lanterns of [[The Causeway]]: an iron cage, four panes of [[Saltglass]], a brass reservoir of
[[Marshlight Oil]]. The smiths of [[Lanternhold]] make them to a pattern that has not changed in
two hundred years.
""",
    ),
    (
        "saltglass",
        "Saltglass",
        LORE,
        "item",
        None,
        (TRADE,),
        "",
        """\
A clear, slightly green glass made at [[The Saltworks]] with sand from the flats. It does not
crack in the cold, which is why every lantern pane is made of it, by right of
[[The Treaty of the Breakwater]].
""",
    ),
    (
        "saltmaking",
        "Saltmaking",
        LORE,
        "tech",
        None,
        (TRADE,),
        "",
        """\
Sea water is let into the pans of [[The Saltworks]] at spring tide, left to thicken in the sun,
then boiled dry over charcoal from [[The Charcoal Camps]]. A good summer gives enough salt to
cure every herring of [[The Herring Fleet]] and to sell the rest to [[Corvane]].
""",
    ),
    (
        "the-first-lantern",
        "The First Lantern",
        LORE,
        "item",
        None,
        (HISTORY, MAGIC),
        "",
        """\
The lantern that [[Ilvane the Lightbearer]] carried across the marsh in year 1. It hung in
[[The Sunken Chapel]] until [[The Drowning Winter]], when it is said to have been broken and its
flame lost. Every lantern of the causeway was lit from it, one from another.
""",
    ),
    (
        "the-guild-charter",
        "The Guild Charter",
        LORE,
        "item",
        None,
        (HISTORY,),
        "",
        """\
A sheet of vellum signed in year 112 that makes [[The Lantern Guild]] keeper of the causeway
and of the island's records. Kept in the last cellar of [[The Guild Archive]]. Its last line
is famous: *the light is owed to all who walk the road*.
""",
    ),
    (
        "the-causeway-charts",
        "The Causeway Charts",
        LORE,
        "item",
        None,
        (GEOGRAPHY,),
        "",
        """\
The Guild's charts of the marsh, redrawn every ten years by the Keepers: every post, every safe
island, every pool that has taken someone. Only Keepers may copy them; [[Elias Venn]] keeps the
originals.
""",
    ),
    (
        "false-lanterns",
        "False Lanterns",
        LORE,
        "item",
        None,
        (),
        "",
        """\
Lights shown on the shore to lure a ship onto the rocks, the oldest trick of wreckers. The
night of [[The Wreck of the Corvane Star]], [[Sister Rowan]] saw three of them.
""",
    ),
    (
        "causeway-law",
        "Causeway Law",
        LORE,
        "generic",
        None,
        (),
        "",
        """\
The few rules everyone on Veyra knows by heart:

1. No one crosses [[The Causeway]] after dark without a bearer of the Guild.
2. No one leaves the causeway, for any reason, at any hour.
3. A lantern of the causeway is never put out, not even on [[Lantern Night]].
4. Whoever hears their name from the marsh does not answer.
""",
    ),
    (
        "lantern-night",
        "Lantern Night",
        LORE,
        "generic",
        None,
        (RELIGION,),
        "fa-solid fa-star",
        """\
The last night of the year, Deepnight 30. Every fire on the island is put out at midnight
except the lanterns of the causeway, so that people can see, for one hour, the only lights that
matter. Then each household relights its hearth from a lantern carried by a Wick.
""",
    ),
    (
        "the-saltharvest-fair",
        "The Saltharvest Fair",
        LORE,
        "generic",
        None,
        (TRADE,),
        "",
        """\
Three days in Saltharvest when the salt is weighed, the herring sold and the debts paid, on
[[The Net Market]] and all along the quay. [[The Saltwrights]] pay for the music.
""",
    ),
    (
        "burial-at-sea",
        "Burial at Sea",
        LORE,
        "generic",
        None,
        (RELIGION,),
        "",
        """\
The dead of Veyra are blessed at [[Chapel of the Tide]] and given to [[The Tide Mother]] at the
ebb, past [[The Breakwater]]. Nobody is ever buried in the marsh: what goes into the marsh does
not stay quiet.
""",
    ),
    (
        "the-veyran-calendar",
        "The Veyran Calendar",
        LORE,
        "generic",
        None,
        (HISTORY,),
        "fa-regular fa-calendar",
        """\
Years are counted from [[The First Lighting]], in the Year of the Lantern. A year has eight
months of thirty days: Frostwane, Thawmoon, Marshrise, Brightwater, Highsun, Saltharvest,
Mistfall and Deepnight. A week has five days: Tideday, Fogday, Lanternday, Saltday and Windday.

The year ends with [[Lantern Night]].
""",
    ),
    (
        "the-old-songs",
        "The Old Songs",
        LORE,
        "generic",
        None,
        (HISTORY,),
        "fa-solid fa-music",
        """\
What Veyra knows of its past, it mostly sings, at [[The Lantern and Anchor]] and on the boats:

- *The Lightbearer*, about [[Ilvane the Lightbearer]]
- *Two Months of Water*, about [[The Drowning Winter]]
- *Salt and Iron*, a rude song about [[The Salt War]], forbidden in the Saltwrights' sheds
""",
    ),
    (
        "rumours-of-salt-hollow",
        "Rumours of Salt Hollow",
        LORE,
        "generic",
        None,
        (),
        "",
        """\
What you hear at the bar, true or not:

- The silver of the *Corvane Star* is hidden somewhere on the island.
- [[Corin the Quiet]] left the Guild because he saw something under the marsh.
- [[The Slate Wyrm]] ate a shepherd last spring.
- The Guild buys more oil every season and lights fewer lanterns.

:::gm Which are true
The silver is in the empty camp of [[The Charcoal Camps]]. Corin left over a secret, not a
monster. The wyrm does not exist. The oil is true: see [[The Dimming]].
:::
""",
    ),
    (
        "the-fen-moot",
        "The Fen Moot",
        LORE,
        "generic",
        None,
        (PEOPLE,),
        "",
        """\
The spring gathering of [[The Reedfolk]] at [[Reedwater]], where marriages, quarrels and the
price of oil are settled, and where the speaker is chosen. Outsiders may come if a Reedfolk
family vouches for them.
""",
    ),
    # ---- Bestiary ----------------------------------------------------------------------------
    (
        "mirelights",
        "Mirelights",
        BESTIARY,
        "creature",
        None,
        (CREATURES,),
        "fa-solid fa-wand-sparkles",
        """\
Pale lights that drift over the pools at night, at the height of a lantern held in hand. They
look like a bearer waiting for you; they are not. [[Lanternlight]] makes them fade.
""",
    ),
    (
        "fenhounds",
        "Fenhounds",
        BESTIARY,
        "creature",
        None,
        (CREATURES,),
        "fa-solid fa-paw",
        """\
Lean grey hounds of [[The Whispering Marsh]] that hunt in silence and never bark. They follow
travellers along the causeway, just outside the light, for hours.
""",
    ),
    (
        "saltcrabs",
        "Saltcrabs",
        BESTIARY,
        "creature",
        None,
        (CREATURES,),
        "",
        """\
Crabs as wide as a cartwheel that come up on the flats of [[The Saltworks]] at spring tide.
Their shells make good shields; catching them makes good stories.
""",
    ),
    (
        "whisper-eels",
        "Whisper Eels",
        BESTIARY,
        "creature",
        None,
        (CREATURES, TRADE),
        "",
        """\
Long white eels of the deep pools of the marsh, which make a faint whistling when they surface.
[[The Reedfolk]] catch them by night, by touch, and render them into [[Marshlight Oil]].
""",
    ),
    (
        "the-slate-wyrm",
        "The Slate Wyrm",
        BESTIARY,
        "creature",
        None,
        (CREATURES,),
        "",
        """\
A grey serpent as long as a ship that is supposed to sleep under [[Greyspire]] and to wake when
a quarry digs too deep. No one has ever seen it, which proves, according to the quarrymen of
[[The Slate Quarries]], how well it hides.
""",
    ),
    (
        "the-listener",
        "The Listener",
        BESTIARY,
        "creature",
        None,
        (CREATURES, MAGIC),
        "fa-solid fa-ear-listen",
        """\
What [[The Reedfolk]] call the voice of [[The Whispering Marsh]]. It whispers at night, it
knows names, and it is silent inside [[Lanternlight]].

:::gm What it is
Something older than the settlers, spread through the whole marsh like roots. It does not hate;
it takes. Those who answer it walk off the causeway smiling. [[Aldous Ashgrove]] answered it.
:::
""",
    ),
]

# (source slug, target slug, relation type, description)
RELATIONS = [
    ("maren-ashgrove", "lantern-guild", "member", ""),
    ("lantern-guild", "lanternhold", "belongs", ""),
    ("old-tobias", "whispering-marsh", "related", ""),
    ("veyran-history", "isle-of-veyra", "related", ""),
    # Read from the source: "Maren Ashgrove, parent: Aldous Ashgrove".
    ("maren-ashgrove", "aldous-ashgrove", "parent", ""),
    ("aldous-ashgrove", "maren-ashgrove", "child", ""),
    ("ilse-cobb", "harlan-cobb", "parent", ""),
    ("harlan-cobb", "ilse-cobb", "child", ""),
    ("elias-venn", "lantern-guild", "member", "Keeper of the Archive"),
    ("petra-holm", "lantern-guild", "member", "A Wick"),
    ("petra-holm", "ilse-cobb", "ally", "Friends since childhood."),
    ("harlan-cobb", "the-saltwrights", "member", "Master"),
    ("mother-ysolde", "order-of-the-tide", "member", "High priestess"),
    ("brother-anselm", "order-of-the-tide", "member", ""),
    ("sister-rowan", "order-of-the-tide", "member", ""),
    ("bram-tull", "the-harbor-watch", "member", "Sergeant"),
    ("dagny-marlowe", "the-hollow-council", "member", "Reeve"),
    ("nessa-of-the-reeds", "the-reedfolk", "member", "Speaker"),
    ("odile-varn", "corvane-trading-company", "member", "Factor"),
    ("jory-flint", "the-black-wick", "member", "Leader, they say"),
    ("mael-dunn", "the-herring-fleet", "member", "Skipper"),
    ("the-saltwrights", "lantern-guild", "enemy", "Since the Salt War, politely."),
    ("the-black-wick", "lantern-guild", "enemy", ""),
    ("bram-tull", "jory-flint", "enemy", "Six years of chasing."),
    ("odile-varn", "dagny-marlowe", "ally", ""),
    ("nessa-of-the-reeds", "maren-ashgrove", "ally", "Wary allies."),
    ("corin-the-quiet", "maren-ashgrove", "enemy", "Since 288."),
    ("the-reedfolk", "reedwater", "belongs", ""),
    ("the-saltwrights", "the-saltworks", "belongs", ""),
    ("order-of-the-tide", "chapel-of-the-tide", "belongs", ""),
    ("the-hollow-council", "salt-hollow", "belongs", ""),
    ("widow-hesper", "the-lantern-and-anchor", "belongs", ""),
    ("teodor-brand", "lantern-guild", "member", "First Guildmaster"),
    ("ilvane-the-lightbearer", "the-first-lantern", "related", ""),
    ("the-listener", "whispering-marsh", "belongs", ""),
    ("whisper-eels", "marshlight-oil", "related", ""),
]

# (title, x, y, page slug, description); y counts from the top of the image, as on screen.
MARKERS = [
    ("Salt Hollow", 430, 800, "salt-hollow", "The only harbor worth the name."),
    ("The Whispering Marsh", 1010, 700, "whispering-marsh", "Stay on the causeway."),
    ("Lanternhold", 1220, 430, "lanternhold", "Where the island's records are kept."),
    ("The Ferrylight", 780, 632, "the-ferrylight", "The first great lantern."),
    ("The Midway Lantern", 960, 587, "the-midway-lantern", "Dark twice last winter."),
    ("The Last Lantern", 1110, 512, "the-last-lantern", "Touch the post for luck."),
    ("Greyspire", 550, 320, "greyspire", "The highest peak of Veyra."),
    ("The Hollowwood", 520, 620, "the-hollowwood", "Oak, holly and charcoal smoke."),
    ("Widow's Rock", 190, 850, "widows-rock", "Mind the reef."),
    ("The Farholms", 1420, 210, "the-farholms", "Sheep and herring."),
]

# Eras: (name, abbrev, colour, start (year, month, day), end or None)
ERAS = [
    ("Age of Lanterns", "AL", "#b7791f", (1, 1, 1), (297, 6, 30)),
    ("The Dimming", "DM", "#4a5568", (297, 7, 1), None),
]

# Calendar entries: (title, start, end or None, page slug or None, description)
ENTRIES = [
    # Lives: a character page with a start and an end.
    ("Teodor Brand", (74, 2, 9), (139, 5, 20), "teodor-brand", ""),
    ("Aldous Ashgrove", (233, 3, 4), (281, 7, 9), "aldous-ashgrove", ""),
    ("The Landing", (1, 2, 10), None, "the-landing", ""),
    (
        "The first lantern is lit on the causeway",
        (1, 3, 4),
        None,
        "the-first-lighting",
        "",
    ),
    ("The Drowning Winter", (57, 7, 20), (58, 1, 25), "the-drowning-winter", ""),
    ("The Lantern Guild is chartered", (112, 6, 12), None, "the-chartering", ""),
    ("The Salt War", (180, 5, 2), (183, 5, 18), "the-salt-war", ""),
    (
        "The Treaty of the Breakwater",
        (183, 5, 18),
        None,
        "the-treaty-of-the-breakwater",
        "",
    ),
    ("The Fever Year", (231, 4, 1), (231, 8, 30), "the-fever-year", ""),
    (
        "The Corvane Star breaks on the reef",
        (268, 7, 14),
        None,
        "the-wreck-of-the-corvane-star",
        "",
    ),
    ("The Widow's Light is lit", (270, 3, 1), None, "the-widows-light", ""),
    (
        "Aldous Ashgrove is lost on the causeway",
        (281, 7, 9),
        None,
        "aldous-ashgrove",
        "",
    ),
    ("Maren Ashgrove becomes Guildmaster", (290, 1, 1), None, "maren-ashgrove", ""),
    (
        "The Midway Lantern goes dark for the first time",
        (297, 7, 3),
        None,
        "the-dimming",
        "",
    ),
    ("Lantern Night", (299, 8, 30), None, "lantern-night", "The last of year 299."),
    ("Veyra today", (300, 2, 18), None, "veyran-history", ""),
]

# The day of each session, by number: (year, month, day).
SESSION_DATES = {
    1: (300, 2, 15),
    2: (300, 2, 19),
    3: (300, 2, 27),
    4: (300, 3, 6),
    5: (300, 3, 14),
}

CAMPAIGN = (
    "The Lantern Road",
    "A first campaign on Veyra: carry a message across the causeway, and find out why the lanterns are going dark.",
)

# Sessions: (number, title, text, page slugs it involves)
SESSIONS = [
    (
        1,
        "Arrival at Salt Hollow",
        """\
The party arrived in [[Salt Hollow]] on the evening tide and was hired by the
[[The Lantern Guild|Lantern Guild]] to carry a message across the causeway.
""",
        ["salt-hollow", "lantern-guild"],
    ),
    (
        2,
        "The Ferrylight",
        """\
[[Petra Holm]] walked the party to [[The Ferrylight]] at dusk. [[Mirelights]] followed them for
an hour; one of the party almost stepped off the stones. Petra keeps saying the lanterns used to
be brighter.
""",
        ["petra-holm", "the-ferrylight", "mirelights"],
    ),
    (
        3,
        "The stilt village",
        """\
A detour by punt to [[Reedwater]]. [[Nessa of the Reeds]] showed them a barrel of
[[Marshlight Oil]] returned by the Guild: half of it is fish oil. Someone is cutting it between
the village and [[The Counting House]].
""",
        ["reedwater", "nessa-of-the-reeds", "marshlight-oil"],
    ),
    (
        4,
        "Smoke in the Hollowwood",
        """\
Following the oil carts, the party found a camp in [[The Hollowwood]] that burns no charcoal. A
man with a burnt hand got away; [[Bram Tull]] thinks he knows who.

:::gm For next time
It was [[Jory Flint]]. The camp holds more than oil.
:::
""",
        ["the-hollowwood", "the-charcoal-camps", "the-black-wick", "bram-tull"],
    ),
    (
        5,
        "The Midway Lantern goes dark",
        """\
Halfway across, in the mist, [[The Midway Lantern]] went out. The whispering said each of their
names. They reached [[Lanternhold]] at dawn and gave the message to [[Maren Ashgrove]], who read
it, and burnt it.
""",
        ["the-midway-lantern", "lanternhold", "maren-ashgrove", "the-listener"],
    ),
]
