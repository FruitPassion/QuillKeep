*[Documentation](README.md)*

# Campaigns and sessions

An optional module to keep the story of your games next to the world.

## Campaigns

In the admin, *Campaigns* > *Add*: title, description (plain text) and
[visibility](organising.md#visibility).

## Sessions

*Sessions* > *Add*: the campaign, a number, a title, a date, the account of what happened
(Markdown) and the **entities**: the pages involved (characters, places, factions…).

Each of those pages then lists them under *Sessions*, so a character's page tells where they were
seen: its latest five as an entity, and every session whose text links to it. A session is visible
to those who can see its campaign.

The editor of a session lists the
[page titles written without a link](health.md#unlinked-mentions), where names are often first
written down.

[GM notes](writing-pages.md#gm-notes) work in sessions too: prepare secrets next to the recap.

A session can be [announced in Discord](announcements.md) when you save it.

## Turn it off

`ENABLE_CAMPAIGNS=false`, or *Instance settings*. It is hidden everywhere; nothing is deleted.
