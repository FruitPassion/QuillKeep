*[Documentation](README.md)*

# Connection graph

How the pages of the wiki connect: through the [links](writing-pages.md#links-between-pages)
written in their texts, and through their relations (ally, enemy, member of, parent...).

![The connection graph of a wiki](images/graph.webp)

## Around a page

Below a page or a folder that connects to something, *Connections* says how many pages it connects
to. Unfold it to draw them: the pages it links to, those that link to it, and its relations. *Two
steps* adds the neighbours of those. On a very connected wiki only the closest 200 pages are drawn.

## The whole wiki

The graph button at the top of the site opens every page at once. The filters keep:

- some kinds of connection: links in texts, family, hierarchy and membership, alliances,
  rivalries, other relations;
- one type of page (characters, places...), one folder, one tag;
- a **period**, when the [calendar](calendar.md) is on: the events dated in it, and the pages
  connected to them. A calendar entry can only date a page of type *Event*.

A character who answers to several chains of command simply has several *member* or *belongs to*
relations.

## Reading the graph

- The colour of a point is the type of the page, and the colour of a line the kind of connection.
  The legend under the drawing names the types.
- **Point at a page** (or tap it): only it, its neighbours and their lines stay bright, and each
  relation is written on its line, with an arrow for those that read one way (*member*, *parent*...).
- **Click** a point to read the start of the page and open it. It stays highlighted until you close
  the panel or click beside the graph.
- A **red ring** is a page that is named but [not written yet](health.md#wanted-pages). Who may add
  pages can create it from there.
- Two pages of the same title are told apart by the page that holds them.

## Moving around

| Tool | What it does |
|---|---|
| **+**, **−**, crosshairs | zoom in, zoom out, recentre |
| *Find a page* | brings a page to the middle and opens it |
| List | the same pages and connections in words, for a keyboard or a screen reader |
| Full screen | the graph takes the whole screen; <kbd>Esc</kbd> brings the page back |

The mouse wheel scrolls the page as usual: hold <kbd>Ctrl</kbd> (<kbd>⌘</kbd> on a Mac) to zoom
with it, and use two fingers on a touch screen. In full screen the wheel zooms on its own. Points
can be dragged apart with the mouse.

On the page of the whole wiki, the filters and the list are kept in the address: copy it to send
someone the same view.

## Who sees what

Each reader only sees the pages they may read, and the connections between them. A link written in
a [GM note](writing-pages.md#gm-notes) is never drawn.

The graph is a module: turn *Connection graph* off in *Instance settings* (or set
`ENABLE_NETWORK=false`) and it disappears. Nothing is deleted.
