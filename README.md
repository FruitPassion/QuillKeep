# Quillkeep

*[Français](README.fr.md)*

A self-hosted wiki for tabletop role-playing worlds: linked pages, campaigns and sessions,
interactive maps, custom calendars, and notes only the game master sees. One deployment serves one
wiki, and everything about it (name, logo, colours, who can sign in) is configuration.

![The home page of a wiki](docs/images/home.webp)

## Features

- **Pages** in Markdown, in a tree, with tags, relations and links with previews
- **GM notes** inside a page, removed on the server for everyone but game masters
- **Maps** from your own images, with markers linked to pages
- **A calendar** with your months, weekdays, eras and seasons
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

## Quick start

You need Docker with the Compose plugin.

```sh
cp .env.example .env        # optional: every setting has a default
docker compose up -d --build
docker compose logs web     # shows the setup token
```

Open <http://localhost:8080/setup/>, enter the token, create the administrator account and name
your wiki. To fill it with a small demo world:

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

Copyright (C) 2026 The project contributors.
