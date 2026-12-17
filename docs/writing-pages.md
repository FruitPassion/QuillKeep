*[Documentation](README.md)*

# Writing pages

In the admin, *Pages* > *Add*. The text is Markdown, in an editor with a toolbar and a preview.

![The editor, with the Markdown coloured as it is written](images/editor.webp)

The editor colours what you write, in the light and the dark theme, in the colour of the
instance: headings, emphasis, lists, quotes, links, tables and code. The syntaxes of the wiki are
coloured too: `[[links]]`, `!page:` and `!map:` lines, image attributes (`{: .img-left }`) and GM
notes, whose block is tinted from `:::gm` to the closing `:::`, as on the site. A fenced code block
is coloured after the language written next to its opening fence (`css`, `html`, `javascript`,
`python`, `shell`, `yaml`, `xml`).

Tables, fenced code blocks (highlighted), footnotes, definition lists, abbreviations and
`!!! note "Title"` boxes work.

A page **without any text** is shown as a folder: the list of its sub-pages.

The page whose slug is `home`, at the root of the tree, is the home page of the wiki.

## Templates

A template is the starting point of a kind of page that comes back often (a character, a place, a
session report): its text, type, icon and tags. *Pages* > *Page templates* > *Add*: give it a name,
a description (shown in the list), and write its text like any page, with the headings you want to
find in every page of that kind. GM notes work, and so do the translations when the wiki has
[several languages](multilingual.md).

To use one, open *Pages* > *Add* and choose it in *Start from a template*, at the top of the form.
The form is filled in with the text, the type, the icon, the tags and the translated texts of the
template; the title, the address and the parent are never taken from it, and what you had already
typed in them is kept. Choose the template before writing: changing it reloads the form. A page
made this way is an ordinary page, and later changes to the template do not reach it.

![The add form, started from a template](images/page-templates.webp)

To turn a page you already like into a template, open it in the admin and press *Make a template*
at the top of its form: the form of a new template opens, filled in with the text, type, icon, tags
and translations of the page, ready to be named and adjusted. Nothing is created until you save.
*Make a template from the selected pages*, in the list of pages, does the same for several pages at
once and creates the templates straight away.

Whoever can add pages can start from any template. Writing templates, and the *Make a template*
buttons, need the *Page template* permissions, which superusers have and which can be given to a
group.

A template is not a page: it is not in the tree, the search, the links or the recent pages.

## Links between pages

```markdown
The island is looked after by [[The Lantern Guild]].
```

Type `[[` in the editor and it lists the pages: keep typing to filter them, then press Enter. The
*mention a page* button does the same from a dialog. Hovering such a link shows a preview of the
page. The syntax is the one of Obsidian:

| Written | Gives |
|---|---|
| `[[The Lantern Guild]]` | a link to the page with that title |
| `[[The Lantern Guild\|the guild]]` | the same, shown as *the guild* (in a table: `\\|`) |
| `[[The Lantern Guild#History]]` | a link to the heading *History* of that page |
| `[[#History]]` | a link to a heading of the page being written |
| `[[Salt Hollow/The Port]]` | the page *The Port* found under *Salt Hollow* |

The name is matched against the titles, ignoring case, then against the addresses (slugs), current
or former. In a wiki with several languages, use the title of the main language: in a translation,
write `[[Title|translated text]]`.

When several pages have the same title, the link goes to the one closest in the tree to the page
that holds it. To choose another one, give its folders; a leading `/` starts from the top of the
tree. The editor writes this for you.

A link to a page that does not exist is shown in red. It starts working as soon as the page is
created; the [wanted pages](health.md#wanted-pages) list them all. Links written in a GM note or in code are not counted as links of the page.

`![[picture.png]]`, the way Obsidian embeds a file, is not supported yet: it is shown as a missing
image.

The older form, `!page:Label:slug`, still works.

A title written without brackets is not a link: the editor lists these
[unlinked mentions](health.md#unlinked-mentions) and links them for you.

### Links to the web

`[text](https://example.org)` links to another site, and so does an address written alone: one that
starts with `https://`, `http://` or `www.` becomes a link by itself. A name with a dot but no start
(`readme.md`, `example.com`) is left as text. Links to other sites open in a new tab and carry
`rel="nofollow"`; links between pages do not. The HTML a text may hold is limited to what the wiki
uses: scripts, styles, event attributes (`onclick`) and addresses other than `http`, `https` and
`mailto` are removed when the page is shown.

### Mentioned in

Below a page or a folder, *Mentioned in* lists the pages whose text links to it, and *Sessions*
the [sessions](campaigns.md) that link to it or name it among their entities, so that a character's
page leads to everything written about them. Past twelve pages, the others are folded. Each reader
sees those they may read. A link written in a GM note does not count, for anyone.

![The pages and sessions that mention a page](images/backlinks.webp)

## Maps

```markdown
!map:veyra
```

Puts the [map](maps.md) with that slug in the text.

## Images

Drop or choose an image in the editor. PNG and JPEG files are converted to WebP; a GIF keeps its
animation. 20 MB at most. Readers can open an image full screen.

Placement and size go after the image:

```markdown
![A lantern](/media/…){: .img-left width="240" }
![The harbor](/media/…){: .img-center .w-75 }
```

`.img-left` and `.img-right` let the text wrap around, `.img-center` does not. Width is in pixels
(`width="320"`) or in percent (`.w-25`, `.w-33`, `.w-50`, `.w-66`, `.w-75`, `.w-100`).

The admin lists the uploaded images and finds those no text uses any more.

> Uploaded images are served directly by the web server: anyone who knows the address of an image
> can see it, even if the page that holds it is private.

## History

Every time a page is saved with a change to its title or its text, in any language, the admin keeps
that version. *History*, at the top of the page form, lists them with who saved them and when.

![What changed between two versions of a page](images/history.webp)

- *Changes* shows what a version changed. Tick two versions to compare any two of them.
- *Restore* shows what would change, then puts that title and text back, in every language. It is
  saved as a new version, so nothing is lost and a restore can itself be undone.

Only the texts are kept: restoring a version does not move the page, nor change who can see it or
its tags. Its address stays as it is, even if the title changes. A page written before the history
existed gets its first version at its next change.

An image shown by any version of a page is kept until the page is deleted, even once it is removed
from the current text.

## GM notes

Write a note for the game master between two lines, `:::gm` and `:::` (the editor has a button):

```markdown
:::gm The lantern
Only game masters read this. Lists, headings and images work inside.
:::
```

The title is optional. A note that is never closed runs to the end of the page, so forgetting the
last line hides too much rather than leaking. The older form, `!!! gm "Title"` with the text
indented by four spaces, still works.

Game masters see the note in a tinted box. Everyone else receives nothing: it is removed on the
server, and left out of search results, link previews and map popups. Because of that, a word that
only appears in a GM note is not found by the search.

Who counts as a game master: see [Accounts](accounts.md#roles).

![A GM note](images/gm-note.webp)

## Points of view

A subject is rarely told the same way by everyone: two factions do not tell the same war, a god is
not the same for the faithful and for their enemies. Write each telling between `:::pov` and `:::`
(the editor has a button, *Point of view*):

```markdown
The war lasted three years.

:::pov [[The Lantern Guild]]
The Saltwrights burnt the first shed.
:::

:::pov [[The Saltwrights]] | rumour
The Guild's own lamplighters set the first fire.
:::
```

Versions that follow each other become the tabs of one group, where they are written; the text
around them is shared. A page can have several groups, and choosing a narrator in one chooses the
same narrator in the others. Without script, the versions follow each other, each under its
narrator. When printed, all of them are shown.

- The narrator is any text. A `[[link]]` links the narrator's page, which then lists this page in
  *Mentioned in*. `:::pov` alone is the neutral version.
- After a `|`, one or several of `probable`, `speculative`, `rumour` (how certain that telling is:
  a mark on its tab) and `gm`. These words are the same in every language of the interface.
- `gm` makes a version that only game masters receive: it is removed on the server like a
  [GM note](#gm-notes), so it is left out of search results and link previews too, and it shows
  with the same mark for them. To make it public, take the word out.
- A GM note can be written inside a version, and a version inside a GM note: what is inside a
  note stays for game masters. Any block written inside another one has its own closing line.
- Like a GM note, a version that is never closed runs to the end of the page.

![The versions of a passage, as tabs](images/pov-tabs.webp)

## Certainty

Not everything the wiki says is established. A page has a *Certainty* (in the admin, under
*Details*): **Confirmed** (the default, no mark), **Probable**, **Speculative** or **Rumour**. Any
other level shows as a mark next to the title of the page, in the results of the search and in the
preview of its links.

The search has a *Confirmed only* box that leaves out everything else. In the admin, the list of
pages can be filtered by certainty. For one version of a passage rather than a whole page, see
[Points of view](#points-of-view).

## Search

The search covers titles and texts, ignores accents ("epee" finds "épée") and matches the
beginning of words. It only returns pages the reader may see.
