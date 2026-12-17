*[Documentation](README.md)*

# Configuration

Everything is read from environment variables, or from `.env` (see [`.env.example`](../.env.example),
which comments each of them). Identity, look, modules and access can **also** be edited in the
admin, under *Instance settings*. A value set in the environment wins, and that field is then
read-only in the admin.

## Address and server

| Variable | Default | What it does |
|---|---|---|
| `SITE_URL` | `http://localhost:8080` | Public address. Drives allowed hosts, CSRF origins and generated links. `https://` turns on HSTS and secure cookies |
| `HTTP_PORT` | `8080` | Host port of the bundled nginx (compose only) |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | from `SITE_URL` | Override what `SITE_URL` implies |
| `SECRET_KEY` | generated, kept in `/data/secret_key` | Django secret key (32 characters at least) |
| `DATA_DIR` | `/data` | SQLite database, uploads, generated secrets |
| `WIKI_IMAGE` | built locally | Run a published image instead of building it |
| `LANGUAGE_CODE`, `TIME_ZONE` | `en`, `Europe/Paris` | Language of the site (`en` or `fr`; locks the setup field) and time zone |
| `SESSION_COOKIE_AGE` | `604800` | Length of a session, in seconds |

## First start

| Variable | Default | What it does |
|---|---|---|
| `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_EMAIL`, `ADMIN_DISCORD_ID` | – | Create the administrator at start, skipping the setup screen |
| `SETUP_TOKEN` | generated | Token the setup screen asks for |

## Identity and look

| Variable | Default | Values |
|---|---|---|
| `SITE_NAME`, `SITE_TAGLINE`, `SITE_META_DESCRIPTION`, `SITE_FOOTER_TEXT` | – | Free text |
| `SITE_THEME` | `classic` | `classic`, `parchment`, `forest`, `arcane`, `neon`, `chrome`, `brass`, `blood`, `dust` |
| `SITE_PRIMARY_COLOR`, `SITE_SECONDARY_COLOR`, `SITE_HEADER_COLOR`, `SITE_FOOTER_COLOR` | the theme's | Hex colour |
| `SITE_HEADING_FONT`, `SITE_BODY_FONT` | the theme's | `inter`, `lora`, `source-serif`, `cormorant`, `playfair`, `cinzel`, `oswald`, `orbitron`, `rajdhani`, `special-elite`, `jetbrains-mono` |
| `SITE_TEXTURE` | the theme's | `none`, `grain`, `paper`, `grid`, `dots`, `scanlines` |
| `SITE_CORNERS` | the theme's | `sharp`, `soft`, `round` |
| `SITE_CARDS` | the theme's | `flat`, `outlined`, `raised` |

## Modules and access

| Variable | Default | What it does |
|---|---|---|
| `ENABLE_CAMPAIGNS`, `ENABLE_CALENDAR`, `ENABLE_MAPS`, `ENABLE_HEALTH`, `ENABLE_NETWORK`, `ENABLE_EXCHANGE` | `true` | `false`: hide that module everywhere (data is kept) |
| `ENABLE_MULTILINGUAL` | `false` | `true`: content in several languages, see [Several languages](multilingual.md) |
| `ENABLE_ANNOUNCEMENTS` | `false` | `true`: announce pages and sessions in Discord, see [Discord announcements](announcements.md) |
| `REGISTRATION_MODE` | `closed` | `closed`, `invite` or `open`: see [Accounts](accounts.md) |
| `PUBLIC_READ` | `true` | `false`: visitors must sign in to read anything |
| `SHOW_RECENT_PAGES` | `false` | `true`: [new and updated pages](organising.md#recent-pages-on-the-home-page) below the home page |
| `AUTO_BACKUP` | `false` | `true`: a daily copy in `data/backups/`, see [Operations](operations.md#backup) |
| `BACKUP_KEEP` | `7` | How many copies of the automatic backup (and of `manage.py backup`) are kept |
| `DISCORD_CLIENT_ID`, `DISCORD_SECRET` | – | Enable "Login with Discord" |

## E-mail

| Variable | Default | What it does |
|---|---|---|
| `EMAIL_URL` | printed in the logs | e.g. `smtp://user:pass@host:587`. With SMTP, the sign-in page offers "Forgot your password?" |
| `DEFAULT_FROM_EMAIL` | `noreply@<host>` | Sender of the e-mails |
| `EMAIL_VERIFICATION` | `none` | `optional` or `mandatory`: confirm e-mail addresses (needs `EMAIL_URL`) |

## Performance and gateway

| Variable | Default | What it does |
|---|---|---|
| `WEB_CONCURRENCY`, `WEB_THREADS` | 2 × CPUs + 1 (at most 8), 4 | Gunicorn workers, and threads per worker |
| `CACHE_URL` | `redis://cache:6379/0` in the compose file | Shared cache (Valkey or Redis). Empty: the database is the cache (slower) |
| `CACHE_MEMORY` | `128mb` | Memory the cache may use |
| `PUBLIC_CACHE_SECONDS` | `10` | How long the gateway may keep a page for visitors who are not signed in (`0`: never) |
| `NGINX_RESOLVER`, `NGINX_UPSTREAM` | `127.0.0.11`, `web:8000` | For runtimes other than Docker: see [Operations](operations.md) |
| `FORCE_REINDEX` | – | `1`: rebuild the search index at the next start |
| `DEBUG` | `false` | Never `true` on a public server |

See [Performance](performance.md) for the details.
