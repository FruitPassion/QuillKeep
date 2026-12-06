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
(of type *Event*) or a campaign session.

The public calendar lists them in order, with their era and season. Pages and sessions show their
own dates. The *overview* shows months, seasons and eras; its "current date" is the latest date
recorded.

An entry linked to a page or a session follows its visibility. An entry that only has a title is
public.

## Turn it off

`ENABLE_CALENDAR=false`, or *Instance settings*. It is hidden everywhere; nothing is deleted.
