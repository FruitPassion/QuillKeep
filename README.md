# Quillkeep

*[Français](README.fr.md)*

A self-hosted wiki for tabletop role-playing worlds: linked pages, campaigns and sessions,
interactive maps, custom calendars, and notes only the game master sees. One deployment serves one
wiki, and everything about it (name, logo, colours, who can sign in) is configuration.

## Why Quillkeep?

- **The self-hosted version is the whole product.** No paid tier and no feature kept for a hosted
  offer: what you run is what everyone runs, under the AGPL.
- **Simple to run.** One `docker compose up` and one SQLite database: no database server, no search
  engine, no outside service, nothing loaded from third parties.
- **Your world is a folder.** The database and the uploads live in one data folder, so moving to
  another host means copying it. A backup is downloaded from the admin while the wiki runs, straight
  to your computer, or made every day if you prefer.
- **Made for the table.** GM notes are removed on the server, not just hidden in the page, and every
  page, group and campaign decides who sees it. Next on the [roadmap](ROADMAP.md): a wiki that knows
  what each table has discovered, and since when.

![The home page of a wiki](docs/images/home.webp)

## Features

- **Pages** in Markdown, in a tree, with tags, relations, and `[[Title]]` links with previews, backlinks and unlinked mentions, as in Obsidian, a history to compare and restore, and templates for recurring kinds of page
- **GM notes** inside a page, removed on the server for everyone but game masters
- **Points of view and certainty**: the same passage told by each faction, in tabs, with how sure each telling is
- **Maps** from your own images, with markers linked to pages, and each place shown on its page
- **Import** of an Obsidian vault or a folder of Markdown files, with a preview
- **A connection graph** around each page and for the whole wiki, filtered by relation or period
- **A calendar** with your months, weekdays, eras and seasons, and a zoomable timeline of its history
- **Discord announcements** (optional): new pages and sessions posted in the channel of the table
- **Campaigns** and sessions that point at the pages they involve
- **Visibility** per page, navigation group and campaign
- **Full-text search**, French and English interface; **content in several languages** (optional)
- **Nine themes** with light and dark modes, previewed live, with self-hosted fonts
- **Sign-in** with a local account, optionally with Discord; open, by invitation or closed
- **Light to run**: SQLite, one Docker Compose project per wiki, nothing loaded from third parties

| | |
|---|---|
| ![A map with a marker open](docs/images/map.webp) | ![A note only the game master sees](docs/images/gm-note.webp) |
| ![The calendar](docs/images/calendar.webp) | ![Instance settings with the live preview](docs/images/appearance.webp) |

## Requirements

Docker with the Compose plugin, on an amd64 or arm64 Linux host. A wiki runs three containers
(application, cache, gateway), about 0.7 GB of images.

| Server | Members reading at the same time | Memory used |
|---|---|---|
| 1 vCPU, 1 GB of RAM | up to ~600 | 0.4 GB (0.6 GB with 20 000 pages) |
| 2 vCPU, 2 GB of RAM | up to ~900 | 0.6 GB |
| 4 vCPU, 4 GB of RAM | up to ~1 800 | 0.8 GB (1.1 GB with 20 000 pages) |

One gaming group, or several, is far below the first line: 1 vCPU and 1 GB are plenty.

- **Visitors who are not signed in** barely count: the gateway answers them from its cache (20 000
  requests per second on one vCPU in the test).
- **Signed-in members** are what counts: their pages are built for each of them. A member opens a
  page every 20 to 60 seconds; the table counts 30 s, and half of what was measured, for a server
  core slower than the test machine's.
- **Pages** cost memory, not speed: a page is served as fast in a wiki of 1 000, 5 000 or 20 000
  pages. Beyond about 10 000 pages, raise `CACHE_MEMORY` to `256mb`.
- **Accounts** that are not reading cost nothing (tested with 10 000).
- **Disk**: the database stays small (50 MB for 5 000 pages and 10 000 accounts in the test); maps
  and images take the most room, and the automatic backup keeps 7 copies of both.
- **Building** the image on the server needs about 0.6 GB of free memory: on a 1 GB server, use the
  published image (`WIKI_IMAGE`) or add swap.

How it was measured: [performance](docs/performance.md#sizing).

## Quick start

You need Docker with the Compose plugin.

```sh
cp .env.example .env        # optional: every setting has a default
docker compose up -d --build
docker compose logs web     # shows the setup token
```

Open <http://localhost:8080/setup/>, enter the token, create the administrator account and name
your wiki. To fill it with a demo world of about a hundred pages:

```sh
docker compose exec web python manage.py seed_demo
```

## Documentation

- [Installation](docs/installation.md) and [configuration](docs/configuration.md)
- [Writing pages](docs/writing-pages.md), [organising the wiki](docs/organising.md),
  [maps](docs/maps.md), [calendar](docs/calendar.md), [campaigns](docs/campaigns.md),
  [look of the site](docs/appearance.md)
- [Accounts and access](docs/accounts.md)
- [Operations](docs/operations.md) (reverse proxy, backup and restore, update) and
  [performance](docs/performance.md)
- [Changelog](CHANGELOG.md) and [roadmap](ROADMAP.md)

## How it's built

I design Quillkeep, decide what goes in and review every change, but most of the code is written
with Claude Code, an AI coding assistant. The demo world was made the same way, its text and its
map (drawn in code): it is only there to try the tool.

What keeps it in check: more than a thousand tests run on every commit, a
[security policy](SECURITY.md), dependency audits, and a real campaign wiki running on it in
production.

There is no AI in the product itself: nothing is generated, nothing is sent anywhere, and your world
stays on your server.

## Support and contributing

- A question or an idea: open a **discussion** on the repository.
- Something broken: open an **issue** (the form asks for the version, shown on the *Instance status*
  page of the admin).
- A security problem: **do not open an issue**, see [SECURITY.md](SECURITY.md).
- To contribute: [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).

## License

[GNU Affero General Public License v3.0 or later](LICENSE). If you run a modified version for
others, you must offer them its source code: the "Powered by" link of the footer points to the
original one, point it to yours (`PROJECT_URL` in
`app/quillkeep/settings/base.py`). Third-party components are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Copyright (C) 2026 Raphael Boudin.
