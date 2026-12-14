# Third-party notices

This project is released under the AGPL-3.0-or-later (see `LICENSE`). It includes or depends on
the following components under their own licenses.

## Front-end (npm, bundled into the site)

| Package | License |
|---|---|
| [Font Awesome Free](https://fontawesome.com/license/free) | Icons CC BY 4.0, fonts SIL OFL 1.1, code MIT |
| [RPG Awesome](https://github.com/nagoshiashumari/Rpg-Awesome) | Font SIL OFL 1.1, CSS MIT, documentation CC BY 3.0; its icons are derived from [game-icons.net](https://game-icons.net/) (CC BY 3.0: Lorc, Delapouite & contributors) |
| [Leaflet](https://leafletjs.com/) | BSD-2-Clause |
| [EasyMDE](https://github.com/Ionaru/easy-markdown-editor) | MIT |
| [PhotoSwipe](https://photoswipe.com/) and its dynamic caption plugin | MIT |
| [SortableJS](https://sortablejs.github.io/Sortable/) | MIT |
| [sigma.js](https://www.sigmajs.org/) and its node border program, [graphology](https://graphology.github.io/) and its ForceAtlas2 layout | MIT |
| [Tailwind CSS](https://tailwindcss.com/), [Vite](https://vite.dev/), vite-plugin-rails (build only) | MIT |

The exact versions and licenses are in `app/package-lock.json`.

## Back-end (Python)

[Django](https://www.djangoproject.com/) (BSD-3-Clause),
[django-unfold](https://github.com/unfoldadmin/django-unfold) (MIT),
[django-allauth](https://allauth.org/) (MIT), django-mptt,
django-colorfield, django-vite, django-environ, Markdown, bleach, Pygments,
gunicorn, redis-py and hiredis (the client of the cache) and their dependencies. Versions and hashes are in `poetry.lock`; each package carries
its own license.

## Services (Docker images, not part of this repository)

[Valkey](https://valkey.io/) (BSD-3-Clause), the shared cache of `docker-compose.yml`, and
[nginx](https://nginx.org/) (BSD-2-Clause), the gateway, run from their official images.

## Fonts and images

The fonts offered in *Instance settings* are served by the instance itself (no external font
service), from the `@fontsource` packages, under the SIL Open Font License 1.1: Inter, Lora, Source
Serif, Cormorant Garamond, Playfair Display, Cinzel, Oswald, Orbitron, JetBrains Mono, Rajdhani and
Special Elite. Each package carries its own license file.

The interface uses no third-party image. The default logo (`app/static/images/common/logo.svg`)
was made for this project and is covered by the project license.
