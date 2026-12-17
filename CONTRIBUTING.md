# Contributing

Thanks for helping. Issues and pull requests are welcome. Everyone taking part is expected to follow
the [code of conduct](CODE_OF_CONDUCT.md).

## Set up

```sh
docker compose -f docker-compose.dev.yml up --build     # https://localhost, hot reload
```

or without Docker (Python 3.13 or later, Node 26, [Poetry](https://python-poetry.org/)):

```sh
poetry install --no-root
cd app && npm ci
npm run dev &                                           # Vite dev server, second terminal
poetry run python manage.py migrate
poetry run python manage.py createcachetable            # shared cache (sign-in rate limit)
poetry run python manage.py seed_demo                   # optional demo world
poetry run python manage.py runserver
```

The first visit opens the setup screen; its token is printed by `bootstrap_instance` in the
server logs (in dev, set `ADMIN_USERNAME` and `ADMIN_PASSWORD` to skip it).

Keep the virtual environment and `node_modules` out of folders that are synced by a file-sync tool
(they break executable bits).

## Before you open a pull request

```sh
cd app
poetry run ruff check --fix .  &&  poetry run ruff format .   # lint, imports, format
poetry run python manage.py makemigrations --check --dry-run
poetry run python manage.py test -t apps apps           # tests
bash ../scripts/audit-dependencies.sh                    # known vulnerabilities (pip-audit, npm)
```

`cleancode.sh` also formats templates, JS and CSS (it needs the virtual environment active).
CI runs the same checks, plus `manage.py check --deploy`, the front-end build and the Docker build.

The project follows the latest **LTS** of Django (5.2 today, then 6.2). To stay ready for the next one,
the tests turn every deprecation warning into an error, and CI also runs them on the next Django
release (an informative job: it does not block a pull request). Do not write code that only works on a
newer Django than the one in `pyproject.toml`.

- A change that users or administrators can see updates its page of [`docs/`](docs/README.md) in the
  same pull request (and its screenshot in `docs/images/` if what it shows changed).
- Add or update **tests** for what you change (`app/apps/*/tests/`). Tests must not depend on the
  interface language, nor on the developer's `.env`: derive from `setup.tests.utils.InstanceTestCase` (`MultilingualTestCase` when the
  multilingual module must be on: addresses then start with a language).
- Wrap user-visible strings for translation, then update the catalogues and translate the new
  entries. English is the source language: no French in code (a test checks it).
  `manage.py makemessages -l fr -i node_modules -i staticfiles -i public` for Python and templates,
  and the same with `-d djangojs` for the admin scripts (`app/frontend/admin/*.js`, which call
  `gettext(...)` and `interpolate(...)`, see `templates/admin/base_site.html`).
- Markdown is rendered with `render_markdown` (in templates: `{{ text|markdownify:request }}`),
  which leaves GM notes out unless the reader may see them. Never output `content_md` or another
  Markdown field raw (search index, previews, JSON): a note would leak.
- Model and field names need an explicit `verbose_name` (a test checks it), so that the admin can
  translate them.
- **No instance-specific content** in the repository: no names of worlds, domains, e-mail
  addresses or secrets. Anything particular to one wiki is configuration (environment or the
  *Instance settings* screen), not code.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`.

## Adding a theme or a font

A theme is an entry of `app/apps/setup/themes.py` (a hue and a chroma that tint the greys, an
accent, a secondary colour, bars, fonts, shape, texture): the picker, the checks and the stylesheet
pick it up. A test runs on every theme and both modes (text, links, bars and buttons must reach
the contrast minimums), so an unreadable theme cannot be added.

A font is an `@fontsource` package imported in `app/frontend/styles/fonts.css` plus an entry of
`app/apps/setup/fonts.py`; add its license to `THIRD_PARTY_NOTICES.md`. Never load fonts or
anything else from an external service.

## After upgrading django-unfold

`app/templates/unfold/helpers/history.html` is a copy of Unfold's "recent actions" panel, with a
filter for the modules that are turned off. Run the tests after each Unfold upgrade: a test
compares the copy with the original and tells you what to bring over.

## Project layout

- `app/apps/` Django apps: `pages`, `campaigns`, `maps`, `timeline`,
  `health` (reports on the wiki, optional), `network` (connection graph, optional), `exchange` (import, optional), `announcements` (Discord announcements, optional), `core` (Markdown, admin site), `accounts` (sign-in), `notifications`,
  `multilingual` (translated content, optional), `setup` (instance settings, first-start setup).
- `app/frontend/` Vite and Tailwind entry points. `app/templates/` Django templates.
- `app/quillkeep/settings/` settings: everything instance-specific is read in `base.py`.

## Pull requests, releases

Pull requests are reviewed on GitHub; the CI must pass. The maintainers then apply a pull request
on their side, and it comes back to `main` as commits that keep you as their author; GitHub then
shows the pull request as closed rather than merged. The history of this repository starts at
version 0.1.1. Versions follow
[Semantic Versioning](https://semver.org/): the maintainers tag them, the image is published on
`ghcr.io` and the notes of the release come from `CHANGELOG.md` (so say in the pull request what
should be in it). A security problem is not reported in an issue: see [SECURITY.md](SECURITY.md).
