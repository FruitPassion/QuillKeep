# Roadmap

This file is generated from the project's tickets each time a version is released. It shows where
the project is going, not a promise: priorities change and nothing here has a date.

Each line is a task, with its priority in brackets (Critical, High, Medium, Low). Tasks that are
done are ticked.

## v0.1.0 – First release

What has to be done before publishing: clean-up, online backup, optional modules, release checklist.

- [x] **Online backup** (High): Back up an instance while it runs, from the admin and on a schedule, without having to store the backup on the server.
- [x] **Optional maps module** (High): Let an instance turn the maps off, like campaigns and the calendar.
- [x] **Simpler forms** (Medium): Remove or rework the Markdown fields that do not need it, such as the descriptions of campaigns and map markers.

## v0.2 – A connected world

The basics of a wiki: backlinks, [[Title]] links in the Obsidian syntax, wanted pages in red, page history, orphan pages, unlinked mentions, maps tied to pages, home page.

- [x] **Page history** (High): Keep the previous versions of a page, compare two versions and restore one.
- [x] **Backlinks** (High): List, at the bottom of each page, the pages that mention it.
- [x] **Wanted pages** (High): List the links to pages that do not exist yet, and show them as red links in the text.
- [x] **[[Title]] links** (High): Link pages with [[Title]], in the same syntax as Obsidian, with an autocompletion in the editor.
- [x] **Orphan pages** (Medium): List the pages that no other page links to.
- [x] **Home page** (Medium): Show the recently created and recently edited pages on the home page.
- [x] **Translated content** (Medium): Translate pages, maps, campaigns and calendar entries into several languages.
- [x] **Unlinked mentions** (Medium): Spot page titles written as plain text and offer to turn them into links.
- [x] **Maps and pages, both ways** (Medium): Show where a place is on its page, and list the maps of the wiki.
- [x] **Connection graph** (Low): A graph of how pages connect, through links and relations: around each page, and for the whole wiki, filterable by relation type and period.

## v0.3 – Bring your world

Moving in and writing: import from Obsidian or a folder of Markdown files, syntax colouring, page templates, consistency checks, favourites.

- [ ] **Import** (High): Import a world from Obsidian or from a folder of Markdown files.
- [ ] **Markdown syntax colouring** (High): Colour the Markdown while writing, including the blocks of the wiki (GM notes, maps, images).
- [ ] **Page templates** (Medium): Start a new page from a template so that recurring kinds of content keep the same structure.
- [ ] **Consistency dashboard** (Medium): Report the pages that lack a summary, tags, a date or a section, with completeness rules per page type.
- [ ] **Favourites** (Low): Mark a page as a favourite or as "read later" with a personal flag.

## v0.4 – What the table knows

A wiki that knows what each table knows, and from when: reveals during sessions, links that appear at a date of the world, mirror pages and certainty, the timeline they build on, Discord announcements.

- [ ] **Mirror pages and certainty** (High): Show how one subject is told by different factions, peoples or eras, and how certain each statement is (confirmed, probable, speculative, rumour).
- [ ] **Conditional links** (High): Links that only appear once a date of the in-world calendar is reached, to avoid spoilers.
- [ ] **Reveals** (High): The game master marks what a session revealed, and the players of that campaign see it from then on.
- [ ] **Timeline view** (Medium): A timeline view of the calendar, besides the list.
- [ ] **Discord announcements** (Medium): Post the news of a campaign in the Discord channel of the table.

## v0.5 – Opening up

Writing together: editing by players (on top of the page history), sign-in with OpenID Connect.

- [ ] **Editing by players** (High): Let the players who are allowed to edit a page do it from the site.
- [ ] **Sign in with OpenID Connect** (Medium): Sign in through any OpenID Connect provider (Authentik, Keycloak, Authelia, Nextcloud...), with access rules that follow the registration mode.

## v0.6 – A deeper world

Richer models of the world: more relation types, a faction matrix, several calendars.

- [ ] **More relation types** (Medium): Add relation types such as origin, evolution and influence to the existing ones (ally, enemy, member, parent...).
- [ ] **Faction matrix** (Medium): A matrix of how factions relate (allied, neutral, at war).
- [ ] **Several calendars** (Low): Support several calendars in one wiki, for peoples that count time differently.

## Later

Good ideas without a date: taken up when the milestones above are well advanced. Some were moved here to keep the milestones above short; none was dropped.

- [ ] **Editorial workflow** (Medium): Scheduled publication and review states (in review, approved) for pages, on top of the existing drafts.
- [ ] **Export** (Medium): Export parts of the wiki as Markdown, PDF or EPUB, to write offline.
- [ ] **Comments** (Low): Comments and private notes on pages, for collaborative writing.
- [ ] **Map layers** (Low): Show several layers (regions, routes, eras) on a single map and switch them on and off.
- [ ] **Narrative metadata** (Low): Record the point of view, the tone or the genre of each page.
- [ ] **Immersive reading mode** (Low): A full-screen reading view with book-like typography, chapter navigation and reading settings.
- [ ] **Printable sheets** (Low): Print characters, factions and items as sheets with an automatic layout.
- [ ] **Random page** (Low): A "random page" button to explore the lore.
- [ ] **Respectful visit statistics** (Low): An optional module that counts visits without cookies, personal data or a consent banner, with a dashboard that includes the searches that found nothing.
- [ ] **Semantic search** (Low): Find pages by meaning and not only by words, and suggest related pages.
- [ ] **Random tables** (Low): Random generators (rumours, loot, encounters, names) written inside pages.
- [ ] **Reading time** (Low): Show the reading time of pages and spot the ones that are too long.
