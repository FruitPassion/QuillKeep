*[Documentation](README.md)*

# Calendar

An optional module: one calendar of your own per wiki, with your months, weekdays and years.

![The calendar](images/calendar.webp)

## Set it up

In the admin, under *Calendar*:

1. **Calendars**: name, weekday names, label of the era, whether negative years are allowed, and
   the months with their length (intercalary days included, as a month).
2. **Eras** (optional): name, abbreviation, colour, start and end. An era may have no start, or no
   end (it is still going on).
3. **Seasons** (optional): name, colour, icon and the date ranges, which may wrap around the end
   of the year.

## Record events

*Calendar entries* > *Add*: a start date, an optional end date, and at least one of a title, a page
(of any type) or a campaign session.

The public calendar lists them in order, with their era and season. Pages and sessions show their
own dates. The *overview* shows months, seasons and eras; its "current date" is the latest date
recorded. The three views (*List*, *Timeline*, *Overview*) are one click apart at the top of each.

An entry linked to a page or a session follows its visibility. An entry that only has a title is
public.

## Timeline

![The timeline of the calendar](images/calendar-timeline.webp)

*Timeline* draws the whole history on one horizontal line, from centuries down to single days:

- **Eras** are the coloured bands behind everything (the colour is the one of the era).
- **Events** are the entries: a point for a date, a bar for a stretch of time.
- **Lives** are the entries of a *Character* page that have an end date: a bar from birth to
  death. A character entry with a start only (a birth, an arrival) stays an event.
- **Sessions** have their own line, with a diamond for each.

Drag to move, `Ctrl` + scroll (or the *+* and *-* buttons) to zoom, and *Show everything* to see
the whole of it again. From the keyboard, click the timeline, then `+`, `-`, the left and right
arrows and `Home`. The timeline first opens on the period where most of the entries are, so that
a long empty age before the first date does not squeeze them.

Every entry is named, or is part of a numbered mark: entries that are too close for their names to
fit are gathered into a filled pill with their number (and a line to the last of them when they
cover a stretch). Click it to zoom in on them, and zooming splits it. Stretches of time and lives
are never gathered. Hover an entry for its title and date; a click opens its page or session.

The filters narrow it by type of page, tag and campaign (the last one only if the
[campaigns](campaigns.md) module is on, and only for campaigns you may read). The address keeps the
filters and the zoom, so a link to the timeline shows what you see.

It follows the visibility of what it draws, like the list: a private page, a page that is not
published or a session of a campaign you cannot read is not sent to the browser at all. With the
campaigns module off, sessions leave the timeline.

The timeline draws every entry in the browser: a few hundred are instant, a few thousand stay
usable (the widest zoom is the slowest).

## Turn it off

`ENABLE_CALENDAR=false`, or *Instance settings*. It is hidden everywhere; nothing is deleted.
