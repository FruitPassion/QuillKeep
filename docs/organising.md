*[Documentation](README.md)*

# Organising the wiki

## The page tree

A page can have a parent; its address follows the tree (`/lantern-guild/maren-ashgrove/`).
Two pages with the same parent cannot share a slug.

In *Pages*, the **Page tree** button shows the whole tree: drag a page to move it, with its
sub-pages.

## Navigation groups

*Navigation groups* are the headings of the side menu (for example "World", "Folk"). Give the
group to a root page; its sub-pages follow. A page can be kept out of the menu with *Show in
navigation*.

On a wide screen the menu stands beside the text and scrolls by itself, opened on the current page.
On a phone or a tablet it is a drawer, opened by the button at the top left; on a phone it also
holds the buttons of the campaigns, maps, calendar, graph, theme and language.

## Page details

- **Type**: character, place, item, organization, event, creature / monster, faction / religion,
  power / spell, technology / artifact, or none. Each type has a colour and an icon.
- **Icon**: your own, from Font Awesome (`fa-solid fa-dragon`) or RPG Awesome (`ra ra-dragon`).
- **Cover image**: shown at the top of the page and in link previews.
- **Published**: off, the page is not shown on the site.
- **Tags**: each tag has a page listing its pages.

## Relations

In the *Relations* tab of a page, link it to others: ally, enemy, member, belongs to, parent,
child, related to, with an optional description. A relation reads from the page you set it on: on
the page of Maren, *Parent: Aldous* says that Aldous is her parent, and *Member of: the Guild* that
she belongs to it. It is listed under both pages, each worded from its side:

| Set on the first page | Shown on the other page |
|---|---|
| Parent | Child |
| Child | Parent |
| Member of | Member |
| Belongs to | Includes |
| Ally, enemy, related to | the same |

## Under a page

Below its text, a page or a folder gathers what the wiki knows about it, in this order: its place
[on the map](maps.md), its relations, the pages [that mention it](writing-pages.md#mentioned-in),
its [sessions](campaigns.md), its [calendar](calendar.md) dates and its
[connections](graph.md). Each reader sees only what they may read, and a part with nothing to show
is left out.

## Visibility

A page, a navigation group and a campaign each have a visibility:

| Visibility | Who sees it |
|---|---|
| Public | everyone, visitors included |
| Groups | the members of the chosen groups, and staff |
| Users | the chosen accounts, and staff |
| Private | staff only |

A restriction applies to the whole branch: a sub-page of a private page, or a page of a private
navigation group, is not public. A page someone may not see answers "not found" and does not
appear in the menu, the lists or the search.

To hide only a part of a page, use a [GM note](writing-pages.md#gm-notes). To close the whole wiki
to visitors, see [Accounts](accounts.md#a-private-wiki).

## Recent pages on the home page

*Instance settings > Recent pages on the home page* (or `SHOW_RECENT_PAGES=true`) lists, below the
text of the home page, the five latest **new pages** and the five latest **updates**. It is off by
default.

![The recent pages of the home page](images/recent-pages.webp)

Each reader sees the pages they may read.

- A page is *new* when it is first published: a draft written long ago is new the day it is
  published.
- It is *updated* when its title or its text changes, in any language. Moving it, tagging it or
  editing only a [GM note](writing-pages.md#gm-notes) does not count.
- A new page is not repeated among the updates. The home page and the folders (pages without text)
  are not listed.

A page published once is not new again: not when it is published again, made visible to more
readers, or reached because its parent is published. A change made outside the admin is only seen at
the next save of the page.

## Notifications

Staff, and the accounts listed as editors of a page, are notified when it changes (the bell in the
header).
