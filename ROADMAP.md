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

Links between pages: backlinks, wanted pages, [[Title]] syntax, orphan pages, maps tied to pages.

- [ ] **Backlinks** (High): List, at the bottom of each page, the pages that mention it.
- [ ] **Wanted pages** (High): List the links to pages that do not exist yet, and show them as red links in the text.
- [ ] **[[Title]] links** (High): Link pages with [[Title]] and an autocompletion in the editor.
- [ ] **Orphan pages** (Medium): List the pages that no other page links to.
- [ ] **Home page** (Medium): Show the recently created and recently edited pages on the home page.
- [ ] **Unlinked mentions** (Medium): Spot page titles written as plain text and offer to turn them into links.
- [ ] **Maps and pages, both ways** (Medium): Show where a place is on its page, and list the maps of the wiki.
- [ ] **Random page** (Low): A "random page" button to explore the lore.
- [ ] **Reading time** (Low): Show the reading time of pages and spot the ones that are too long.

## v0.3 – Faster writing

The editor and the structure of pages: syntax colouring, templates, metadata, consistency checks, history, favourites.

- [ ] **Page history** (High): Keep the previous versions of a page, compare two versions and restore one.
- [ ] **Markdown syntax colouring** (High): Colour the Markdown while writing, including the blocks of the wiki (GM notes, maps, images).
- [ ] **Page templates** (Medium): Start a new page from a template so that recurring kinds of content keep the same structure.
- [ ] **Consistency dashboard** (Medium): Report the pages that lack a summary, tags, a date or a section, with completeness rules per page type.
- [ ] **Narrative metadata** (Low): Record the point of view, the tone or the genre of each page.
- [ ] **Favourites** (Low): Mark a page as a favourite or as "read later" with a personal flag.

## v0.4 – At the table

Campaigns, calendar and factions: reveals, Discord announcements, timeline, several calendars, conditional links, relations.

- [ ] **Reveals** (High): The game master marks what a session revealed, and the players of that campaign see it from then on.
- [ ] **Typed relations** (Medium): Say how two pages relate (ally, enemy, origin, evolution, influence) instead of a plain link.
- [ ] **Timeline view** (Medium): A timeline view of the calendar, besides the list.
- [ ] **Discord announcements** (Medium): Post the news of a campaign in the Discord channel of the table.
- [ ] **Faction matrix** (Medium): A matrix of how factions relate (allied, neutral, at war).
- [ ] **Several calendars** (Low): Support several calendars in one wiki, for peoples that count time differently.
- [ ] **Conditional links** (Low): Links that only appear once a date of the in-world calendar is reached, to avoid spoilers.

## v0.5 – Opening up

Adoption and sharing: import, export, OpenID Connect, editing by players, editorial workflow, statistics, semantic search.

- [ ] **Import** (High): Import a world from Obsidian or from a folder of Markdown files.
- [ ] **Editing by players** (High): Let the players who are allowed to edit a page do it from the site.
- [ ] **Editorial workflow** (Medium): Drafts, scheduled publication and review states (draft, in review, approved, published) for pages.
- [ ] **Export** (Medium): Export parts of the wiki as Markdown, PDF or EPUB, to write offline.
- [ ] **Sign in with OpenID Connect** (Medium): Sign in through any OpenID Connect provider (Authentik, Keycloak, Authelia, Nextcloud...), with access rules that follow the registration mode.
- [ ] **Respectful visit statistics** (Low): An optional module that counts visits without cookies, personal data or a consent banner, with a dashboard that includes the searches that found nothing.
- [ ] **Semantic search** (Low): Find pages by meaning and not only by words, and suggest related pages.

## Later

Good ideas without a date: taken up when the milestones above are well advanced.

- [ ] **Mirror pages and certainty** (Medium): Show how one subject is told by different factions, peoples or eras, and how certain each statement is (confirmed, probable, speculative, rumour).
- [ ] **Translated content** (Medium): Translate pages, maps, campaigns and calendar entries into several languages.
- [ ] **Comments** (Low): Comments and private notes on pages, for collaborative writing.
- [ ] **Map layers** (Low): Show several layers (regions, routes, eras) on a single map and switch them on and off.
- [ ] **Immersive reading mode** (Low): A full-screen reading view with book-like typography, chapter navigation and reading settings.
- [ ] **Printable sheets** (Low): Print characters, factions and items as sheets with an automatic layout.
- [ ] **Character relationship graph** (Low): A network view of characters and their links (family, hierarchy, rivalry), filterable by period.
- [ ] **Random tables** (Low): Random generators (rumours, loot, encounters, names) written inside pages.
