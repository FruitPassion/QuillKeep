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

## Show it

Maps have no page of their own: put one in the text of a page or a session:

```markdown
!map:veyra
```

An unpublished map is not shown. A published map has no visibility of its own: do not rely on a
private page to keep its map secret.

## Turn it off

`ENABLE_MAPS=false`, or *Instance settings*. The maps leave the admin and their addresses answer
"not found"; a `!map:` in a text shows *Map not found*. Nothing is deleted: turn the module back on
and every map is there again.
