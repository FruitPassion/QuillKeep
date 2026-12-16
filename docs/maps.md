*[Documentation](README.md)*

# Maps

A map is an image of yours with markers on it.

![A map with a marker open](images/map.webp)

## Add a map

In the admin, *Maps* > *Add*:

1. Title, slug and image.
2. The **width and height of the image, in pixels**.
3. The zoom levels (minimum, maximum, default). A negative zoom shows a large image smaller.
4. Save once: the preview appears.

## Markers

Add a marker, click in one of its fields, then click on the preview: its position is filled in.
Markers can also be dragged. `X` counts from the left edge, `Y` from the **bottom** edge.

A marker has a title, an optional short description (plain text), and a link: a page of the wiki, or else
a web address. *Marker icons* lets you upload your own pins.

A marker without an icon of its own is drawn as a pin in the accent of the site. When the theme
colours the types of page, a marker that leads to a page takes the colour and the icon of that page.

## Show it

The *Maps* page, at `/maps/` and in the header, lists the published maps.

![The list of the maps](images/maps-list.webp)

Each map has a page of its own, `/maps/veyra/`. Add `?marker=<id>` to open it on a marker, which is
then highlighted: *View on the map*, below a page, gives such an address.

A map can also be put in the text of a page or a session:

```markdown
!map:veyra
```

## On the page of a place

A page that a marker points to shows a small map, *On the map*, after its text: centred on the
marker, with a link to the whole map. When several maps point to the page, it shows the first one by
title and links to the others.

![A page with its place on the map](images/map-on-page.webp)

## Who sees what

An unpublished map is not shown. A published map has no visibility of its own: do not rely on a
private page to keep its map secret.

A marker that leads to a page is only shown to those who can read that page. A marker of a draft
page, or of a page under a draft, is shown to nobody until the page is published; the map editor of
the admin still shows it. A marker without a page is shown to everyone, and so is the image of the
map: what is drawn or written on it is not hidden.

## Turn it off

`ENABLE_MAPS=false`, or *Instance settings*. The maps leave the admin and their addresses answer
"not found"; a `!map:` in a text shows *Map not found*. Nothing is deleted: turn the module back on
and every map is there again.
