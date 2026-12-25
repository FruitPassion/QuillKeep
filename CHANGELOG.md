# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2026-12-25

### Added

- **Points of view**: a passage can be told by several narrators, between `:::pov Narrator` and
  `:::` (a *Point of view* button in the editor asks for the narrator, how certain that version is
  and whether only game masters see it). Versions that follow each other become tabs, and choosing a
  narrator in one group chooses it in the others; without script they are listed one under the
  other. A `[[link]]` as the narrator puts the page among the pages that mention the narrator's.
  `| gm` makes a version that only game masters receive, removed on the server like a GM note.
- **Certainty**: a page can be marked *Probable*, *Speculative* or *Rumour* (*Confirmed* by
  default). The mark shows next to the title, in the search results and in the previews of links, and
  the search has a *Confirmed only* box. A version of a passage takes `| probable`, `| speculative`
  or `| rumour` too.
- **Discord announcements** (a module, off by default: `ENABLE_ANNOUNCEMENTS`). Webhooks, made in the
  admin, post a new page, a changed page or a new session in a Discord channel, with a link to the
  wiki. A general channel only gets what every visitor can read; the webhook of a campaign is the
  channel of that table. A message never holds a GM note, and a change that only touches one is not
  announced. Saving never waits for Discord, and a *Do not announce on Discord* box covers minor
  corrections. The webhook address is kept secret in the admin.
- A timeline of the calendar, next to the list: the eras as coloured bands, the entries as points or
  stretches of time, the lives of characters (birth to death) and the sessions on their own lines.
  Zoom from centuries to days, drag to move, filter by type of page, tag and campaign; touching
  entries too close to show their names are gathered into a numbered pill, and a click on it zooms in. It shows what the visitor
  may read, and no session when the campaigns module is off.

### Changed

- A calendar entry may be linked to a page of any type, not only an event: a character entry with an
  end date is drawn as a life on the timeline.
- The compact timeline under the list of the calendar is replaced by the new *Timeline* view.
- A web address written alone in a page becomes a link only when it starts with `https://`,
  `http://` or `www.`. A name such as `readme.md` or `example.com` is no longer turned into a link
  to a site that does not exist.
- Only links to other sites ask search engines not to follow them (`rel="nofollow"`); links between
  pages no longer do.
- The text of a `<script>` or `<style>` block written in a page is no longer shown: it is removed
  with its tags.

### Fixed

- Turning a module on or off in the instance settings now updates the menu of the admin as soon
  as you save, without reloading the page by hand.
- A calendar entry linked to a page that is not published, or that sits under one that is not, is no
  longer listed (its link led to an error page).

### Security

- A GM note no longer ends at the closing line of a block written inside it: the rest of the note
  was shown to everyone. Blocks inside a block now each have their own closing line.
- The text kept for link previews and for comparing versions did not always leave out a GM note: one
  written in a quote, one with an indented `:::` line inside, and a `!!! gm` note in a text saved
  with Windows line endings. They are now left out like anywhere else.
- The HTML of the pages is cleaned by nh3, which is maintained, instead of bleach, which is not
  anymore. Pages render faster (up to three times on a long page), and so does the live preview of
  the editor.

### Performance

- Pages are faster for signed-in members, and a server serves about twice as many of them: what
  links to a page and the sessions that mention it are kept instead of being looked up on every
  visit, and unlinked mentions are only counted for staff, the only ones who can fix them.

### Upgrade notes

- If a GM note of your wiki has another block inside, or is written in a quote, run
  `docker compose exec web python manage.py rebuild_index` and
  `docker compose exec web python manage.py rebuild_page_links` once after the update. Pages are
  protected at once, but the search index and the recorded links keep what the former version read
  in a note until the page is saved again. When in doubt, run both: they only take a moment.
- A block inside a GM note now needs its own closing `:::`. A note that had a single one for both
  runs to the end of the page: players see less than before, never more. Add the missing line.

## [0.3.0] - 2026-12-17

### Added

- Page templates: in the admin, under *Pages*, write a template (text, type, icon and tags, with its
  translations) and start a new page from it with the *Start from a template* list at the top of the
  *Add* form. The title, the address and the parent stay yours. The *Make a template* button on the
  form of a page copies it into a new template to name and adjust; *Make a template from the selected
  pages*, in the list of pages, does it for several at once.
- Personal marks on pages: a signed-in account can mark a page as a favourite (star) or as something
  to read later (bookmark) with the buttons under its title, and finds its marked pages on the new
  *Favourites* page, linked by a star in the header. Marks are private to their owner, and a page
  that can no longer be read leaves the list.
- *Import*, in the admin under *Pages*, and `manage.py import_markdown <folder or .zip>`: bring in an
  Obsidian vault or any folder of Markdown files. Folders become the tree of pages, `[[links]]` keep
  working (and `[text](note.md)` links become `[[Note|text]]`), the properties give the tags, the type
  and the other names of each page, and the images that notes show are stored as the editor's are.
  A preview says what would be created, which links lead nowhere and which pages already exist; the
  import is all or nothing. Pages arrive private unless you choose otherwise. It is a new optional
  module, on by default (`ENABLE_EXCHANGE`).
- The Markdown editor colours the text as it is written, in the light and the dark theme: headings,
  emphasis, lists, quotes, links, tables and code, plus the syntaxes of the wiki (`[[links]]`,
  `!page:` and `!map:`, image attributes, GM notes tinted from `:::gm` to `:::`). Code blocks are
  coloured after their language.

### Changed

- Headings in the Markdown editor keep a size close to the text, instead of growing with the
  width of the window.
- Markers on a map that have no image of their own are drawn as a pin in the accent of the site,
  or in the colour and with the icon of the page they lead to when the theme colours the types of
  page. Their popup is a card of the theme, light or dark, with a button that opens the page.
- A long breadcrumb is shortened with an ellipsis (the full title shows when hovering it) instead
  of pushing the icons and the search to a second line; on a narrow screen it has a line of its
  own.

### Fixed

- In the language menu, the language in use is ticked and highlighted: on a light page it looked
  disabled.

### Upgrade notes

- Accounts that are not superusers need the *Page template* permissions (*Users* or *Groups* in the
  admin) to write templates and to use the *Make a template* button. Every account that can add
  pages can already start a page from a template.

## [0.2.0] - 2026-12-14

### Added

- Maps and pages, both ways: a page that a map marker points to shows a small map of the place, *On
  the map*, with a link to the whole one. A *Maps* page, in the header, lists the maps, and each map
  has a page of its own (`/maps/<map>/`, `?marker=<id>` to open it on a marker).
- Links between pages written `[[Title]]`, as in Obsidian: shown text (`[[Title|text]]`), links to
  a heading (`[[Title#Heading]]`), and folders to tell apart pages of the same title. The editor
  lists the pages as you type `[[`. The former `!page:Label:slug` still works.
- *Wanted pages*, in the admin: the pages that pages, sessions and calendar entries link to but
  nobody has written yet, with a button to create each one. It is part of a new *Wiki health* module,
  on by default (`ENABLE_HEALTH`).
- *Mentioned in*, below a page or a folder: the pages and sessions whose text links to it.
- *Unlinked mentions*: the editor of a page or of a session lists the page titles written as plain
  text, each with a button that turns it into a link, and *Link all*. A page shows its count to
  those who may change it, the editor can list the texts that name a page without linking to it,
  and titles that are common words can be ignored. Part of the *Wiki health* module.
- *Orphan pages*, in the admin: the pages that nothing refers to (no link, relation, session, map
  marker or calendar entry), with a button to find the texts that already name each one. Part of the
  *Wiki health* module.
- A history of each page, under *History* in the admin: every saved version of its title and text,
  translations included, with who saved it and when. Compare any two versions and restore one. An
  older page gets its first version at its next change.
- A connection graph of how pages connect, through `[[links]]` and relations: around each page
  (folded until asked for), and for the whole wiki, filterable by kind of connection, type of page, folder, tag and period, with a
  search, a full screen, a list view and filters that can be shared by their address. Pages that are
  named but not written show as red rings. It is a new module, on by default
  (`ENABLE_NETWORK`), and it shows each reader only what they may read.
- Recent pages on the home page: the latest new pages and the latest rewritten ones, each reader
  seeing those they may read. Off by default: turn it on in *Instance settings* or with
  `SHOW_RECENT_PAGES`.

### Changed

- The demo world of `manage.py seed_demo` grows to about a hundred linked pages: places, people,
  factions, history, beliefs and creatures of the island, with game master notes, relations, ten
  map markers, two eras and fourteen dated events, and a campaign of five sessions.
- What the wiki knows about a page is gathered under its text, in small: the map, relations, the
  pages that mention it, sessions, calendar dates and connections. Sessions make one list, past
  twelve mentions the others are folded, and folders show all of it too.
- On phones and tablets the side menu is a drawer behind a button, instead of a long list under the
  text, and the header of a phone holds on one row. On a wide screen the menu scrolls by itself,
  opened on the current page.

- An image removed from a page is no longer deleted while an earlier version of the page shows it:
  it stays on the server, at the same address, until the page is deleted.

### Fixed

- A relation shown under the page it points to is worded from that page: a parent reads *Child*
  from the other side, and *Belongs to* reads *Includes*.
- A link to a page that does not exist is shown in red, instead of looking like an external link.
- The table of contents and links to a heading work, and no longer open a new tab.
- `!page:…` and `!map:…` written in code are shown as written, instead of turning into raw HTML,
  and a mention written in code is no longer recorded as a link.
- The first Discord sign-in of an allowed Discord user tied to an account (the administrator given
  at setup or by `ADMIN_DISCORD_ID`, or a user set in *Allowed Discord users*) opens that account,
  instead of asking for an e-mail address to create a new one.

### Security

- A map marker that leads to a page is no longer shown to those who cannot read that page: it gave
  away the name of the place and the address of the page.

### Upgrade notes

- `graph` is now an address of the site: a top-level page with that address must be given another
  one, or it can no longer be opened.
- The pages that already exist take their creation date as their publication date, for the recent
  pages of the home page.
- The update makes the thumbnails of the existing maps. Nothing to run.
- Run `python manage.py rebuild_page_links` once, so that the `[[links]]` already written in your
  pages and sessions are recorded.

## [0.1.1] - 2026-12-14

### Changed

- The READMEs open with why to choose Quillkeep.
- The roadmap is reorganised: page history comes with the links of v0.2, the import from Obsidian
  moves up to v0.3, and v0.4 is about what each table knows (reveals, conditional links, mirror
  pages). Nothing was dropped.

## [0.1.0] - 2026-12-14

First release.

### Added

**Content**

- Pages written in Markdown, in a tree (drag and drop in the admin), with tags, relations between
  pages, mentions (`!page:`) and links with previews, images sent from the editor, and a cover image.
- **GM notes**: `:::gm` ... `:::` blocks, shown only to game masters (a *Player / Game master* role on
  accounts, superusers included) in a box of their own. They are removed on the server for everyone
  else, and kept out of search, link previews and map popups.
- **Maps** from your own images, with markers (icons, links to pages) and the `!map:` shortcode.
- **A calendar** with your own months, weekdays, eras and seasons, and dated events.
- **Campaigns** and sessions that point at the pages they involve.
- **Visibility** per page, navigation group and campaign, for users and groups; public or private
  wikis (`PUBLIC_READ=false`).
- **Full-text search** on SQLite FTS5, inside the database: accents are ignored ("epee" finds
  "épée"), a word is found by its beginning, matches are highlighted, and there is no separate
  index to back up (`manage.py rebuild_index` rebuilds it).
- Notifications of changes, with a count of the unread ones.
- Interface in French and English; the admin names and the scripts of the editor are translatable.
- **Multilingual module** (off by default, `ENABLE_MULTILINGUAL`): every text of the wiki can be
  translated from the administration, addresses start with the language, a notice tells when a
  translation is missing, and search follows the language. Without it the wiki has the one language
  of the setup, chosen from the browser, then the server, then English.

**Setting up and running**

- First-start setup in three steps (`/setup/`: token, account and wiki, optional Discord), protected
  by a token printed in the server logs, and `manage.py bootstrap_instance` to set an instance up from
  `ADMIN_*` without a browser. `manage.py seed_demo` builds a small demo world with a home page, a
  map and a few dated events.
- *Instance settings* in the admin: name, tagline, description, logo, favicon, default language,
  footer text, public or private wiki, registration mode, Discord application, and the look of the
  site. Environment variables override them (`.env.example`, including `SITE_URL`, `DATA_DIR`,
  `EMAIL_URL`).
- *Instance status* in the admin: version, database, uploads, disk, search index, e-mail, settings
  forced by the environment, performance (cache, workers, page cache), the last backup and warnings.
- **Online backup**, without stopping the site: a *Download a backup* button in *Instance status*
  (the archive is streamed to the browser, nothing is kept on the server; a dedicated permission),
  `manage.py backup` and an optional daily copy with rotation (`AUTO_BACKUP`, `BACKUP_KEEP`), and
  `manage.py restore`.
- Local sign-in (username or e-mail and password), optional Discord sign-in, and three registration
  modes: closed, open (`REGISTRATION_MODE=open`) or **by invitation** (links made in the admin, valid 7
  days and usable once). "Forgot your password?" when `EMAIL_URL` points to an SMTP server,
  `EMAIL_VERIFICATION` (`optional` or `mandatory`), and every page of django-allauth in the look of
  the site.
- Campaigns, the calendar and the maps are optional modules, chosen during the setup, in *Instance
  settings* or with `ENABLE_CAMPAIGNS` / `ENABLE_CALENDAR` / `ENABLE_MAPS`. Turning one off hides it
  and keeps its data.
- **Look of the site**: nine themes (classic, parchment, forest, arcane, neon, chrome, brass, blood,
  dust) in light and dark, with a theme picker and a **live preview** that follows each change
  without saving or reloading; secondary, header and footer colours; fonts served by the instance
  itself (nothing is loaded from third parties); background textures or image, corner and card
  styles, a banner on the home page; a colour and an icon per type of page. Settable from the
  environment (`SITE_THEME`...).
- One Docker Compose project per wiki: no fixed container, volume or network names, one `data` volume
  per instance, an image that runs unprivileged, a gateway (nginx) and a shared cache (Valkey), a
  `/healthz` endpoint and a container health check. SQLite only, in WAL mode.
- Error pages (400, 401, 403, 404, 405, expired form, 429, 500) in the look of the sign-in pages, and
  pages served by the gateway while the application restarts (502/503/504) or an upload is too big
  (413). The gateway reads `NGINX_RESOLVER` and `NGINX_UPSTREAM`, so it also runs outside Docker's
  own network.
- Licensed under the AGPL-3.0-or-later.

### Performance

A wiki of 5 000 pages shows a page in 6 to 9 ms (7 to 12 SQL queries, the same number whatever the
size of the wiki), and the gateway serves the pages of visitors who are not signed in from its cache
(about 0.3 ms). Measured on a laptop with `scripts/perf/profile_views.py`; see
[docs/performance.md](docs/performance.md).

- Who may see which page is computed once for the whole wiki, in 9 queries, and kept in the shared
  cache (`pages.access`).
- The navigation sends the roots of each group and the branch that leads to the page being read.
- Rendered Markdown, the settings of the instance, the navigation and the count of unread
  notifications are kept in the shared cache; a mention of a page costs no query of its own;
  notifications are created in one statement.
- **Valkey** (a cache in memory, shared by the workers) is part of the compose file; `CACHE_URL` points
  to it. Without it the database is the cache; if it stops answering, the site goes on, slower.
- Gunicorn runs several workers with threads (`WEB_CONCURRENCY`, `WEB_THREADS`), loads the
  application once, and the SQLite connections stay open.
- The gateway keeps the pages of visitors who are not signed in for a few seconds
  (`PUBLIC_CACHE_SECONDS`), compresses text, and tells browsers to keep the files of the build for a
  year. The language menu is a link, not a form, so that these pages are the same for everybody.
- Links to pages carry the language (`/fr/page/`). The map library (150 KB) is only loaded by the
  pages that have a map.
- `manage.py seed_perf` (development only) builds a big wiki; `scripts/perf/` has the profile of the
  views and a k6 load test.

### Security

- The HTML of the Markdown is sanitised (bleach); the popup of a map marker escapes its title and
  description, and links only `http(s)` addresses.
- Images sent from the Markdown editor are checked by their content (PNG, JPEG, WebP or GIF, 20 MB at
  most), not by their name.
- nginx serves `/media/` and `/static/` with `X-Content-Type-Options: nosniff`, and `/media/` with a
  restrictive `Content-Security-Policy`.
- A production instance refuses a `SECRET_KEY` shorter than 32 characters or a placeholder. The
  sign-in rate limit is shared by all the workers.
- The product follows the LTS of Django (5.2); `scripts/audit-dependencies.sh` and the *Audit*
  workflow check the dependencies for known vulnerabilities on every push and every week.

### Known issues

- The history of the admin quick search (Ctrl+K) is kept by the browser: an entry for something that
  was deleted answers with a 404 page.
