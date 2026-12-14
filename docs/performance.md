# Performance

Quillkeep aims to be limited only by the visitor's network: from ten readers to ten thousand at the
same time, on one server, with SQLite. This page explains how it gets there, how to tune it, and
how to measure it.

## How a page is served

```
visitor ── nginx ──────────────────────────────────────── gunicorn (workers × threads) ── SQLite
            │  pages for visitors who are not signed in      │
            │  kept a few seconds (proxy cache)              └── Valkey (shared cache)
            └─ /static/, /media/: files, compressed, cached by the browser
```

| What | How | Where |
|---|---|---|
| Pages of visitors who are not signed in | kept by nginx for ~10 s; one request refreshes a page while the others get the old copy | `PublicCacheMiddleware`, `nginx.conf.template` |
| Who may see which page | computed for the whole wiki at once (9 queries), kept per visitor, a lookup in a set after that | `pages/access.py` |
| Navigation | the groups, their roots and the branch of the page read (not the whole tree) | `pages/nav.py` |
| Rendered Markdown | kept by text, language, translation and GM-notes right; `!page:` mentions resolved in one query, `[[links]]` from the structure of the wiki in memory | `core/utils/markdown.py` |
| Settings of the instance | kept (theme CSS included), rebuilt only when they change | `setup/services.py` |
| Unread notifications | kept per user, forgotten when one is added or read | `notifications/queries.py` |
| Files of the build | name = hash of the content, so `Cache-Control: immutable`, 1 year | `nginx.conf.template` |
| Map library (Leaflet) | downloaded only by pages that have a map | `frontend/application/app.js` |
| Connection graph | pages, links and relations read once for the whole wiki, filtered per visitor; the drawing library only downloaded when a graph is unfolded (or on the page of the whole wiki) | `network/graph.py`, `frontend/application/app.js` |

Everything that is cached is stored under a **version number** kept in the same cache. A change that
matters (a page, a group, a right, a setting, a page or a map appearing or moving) starts a new
version, so what was cached is never read again; nothing is invalidated key by key. If the cache
loses the number, it gets a new one, and everything is computed again.

### The cache

`CACHE_URL` (e.g. `redis://cache:6379/0`) points to [Valkey](https://valkey.io) or Redis; the compose
file of the project starts one (`CACHE_MEMORY`, 128 MB by default, nothing is written to disk).
Without `CACHE_URL` the database is the cache: slower, but nothing else to run.

The cache never takes the site down: when it does not answer, a read is a miss, a write is dropped,
and for five seconds the application stops asking (so a cache that hangs does not cost a timeout on
each read). The sessions are in the cache **and** the database.

### Workers

`WEB_CONCURRENCY` (processes, default 2 × CPUs + 1 and at most 8) and `WEB_THREADS` (per process,
default 4). About 100 MB of memory per process. The application is loaded once and forked, with the
map of the wiki already in memory. SQLite connections stay open (`CONN_MAX_AGE`) and are tuned when
they open (WAL, `mmap`, ...).

### The gateway

nginx is sized for a crowd (`worker_connections 8192`, file descriptors, compression of text, open
file cache). A page is kept only if the application says so (`X-Accel-Expires`), which it does only
for a plain `200` answer to a `GET`, with no cookie in either direction, for a visitor with no
session cookie. A signed-in visitor always reaches the application. `PUBLIC_CACHE_SECONDS=0` turns
the page cache off (a change then shows at once for everybody; the delay is otherwise at most that
many seconds for visitors who are not signed in).

Behind another reverse proxy (Caddy, Traefik...), terminate TLS and HTTP/2 there and forward to the
gateway of the project; its cache works the same.

## Watching it

The admin page *Instance status* (`/admin/setup/instancesettings/status/`) has a *Performance*
section: whether the cache answers and how fast, its memory, hit rate and the entries it had to drop
(raise `CACHE_MEMORY` if there are any), the workers, and the page cache. `?check=1` adds the cost of
rebuilding the access map and the navigation from nothing, which is what the first request after a
change pays.

## Measuring

```bash
cd app
export DJANGO_SETTINGS_MODULE=quillkeep.settings.dev DATA_DIR=/tmp/quillkeep-perf
python manage.py migrate
python manage.py seed_perf --pages 5000 --users 10000     # development only (needs DEBUG)
python ../scripts/perf/profile_views.py --runs 20 --markdown
```

`profile_views.py` goes through Django's test client (no network, no web server): it measures the
cost of the application itself, in SQL queries and milliseconds per view, for a visitor who is not
signed in, a member and a staff user. `CACHE_URL` in the environment measures with the shared cache.

`scripts/perf/load.js` is a [k6](https://k6.io) scenario for the whole stack (nginx, gunicorn, cache);
its header explains how to run it. What matters to a server is requests per second, not "users": a
reader asks for a page every 20 to 60 seconds, so ten thousand readers at the same time are about 200
to 500 requests per second.

## Results

Laptop (12 threads), Django 5.2, SQLite, a wiki of **5 000 pages and 10 000 users**.

### Cost of the application, per view (`profile_views.py`)

Before (no cache, the access of every page asked of the database):

| view | visitor | SQL queries | time | HTML |
|---|---|---|---|---|
| home, any page, folder, campaign | not signed in | ≈ 8 900 | 4.1–4.2 s | 470 KB |
| | member | ≈ 9 000 | 9.2–9.7 s | 490 KB |
| | staff | ≈ 9 000 | 10.7–11.8 s | 2.4 MB |
| search | not signed in / member / staff | 393 / 1 010 / 1 111 | 137 / 358 / 360 ms | 24–33 KB |

After (shared cache = Valkey):

| view | not signed in | member | staff | HTML |
|---|---|---|---|---|
| home | 9 queries, 7 ms | 12 queries, 9 ms | 11 queries, 8 ms | 19–31 KB |
| page | 7 queries, 8 ms | 9 queries, 8 ms | 8 queries, 8 ms | 24–37 KB |
| folder | 7 queries, 6 ms | 8 queries, 7 ms | 8 queries, 7 ms | 24–33 KB |
| search | 3 queries, 13 ms | 4 queries, 15 ms | 4 queries, 20 ms | 24–33 KB |
| campaign | 3 queries, 7 ms | 5 queries, 8 ms | 4 queries, 6 ms | 27–36 KB |
| preview (JSON) | 1 query, 2 ms | 3 queries, 3 ms | 2 queries, 3 ms | – |

The number of queries no longer depends on the number of pages (it is tested:
`pages/tests/test_performance.py`).

### Whole stack (`load.js`, k6 on the same machine, 817 different pages)

| Load | Result |
|---|---|
| 1 000 req/s, 10 % signed-in members | p95 17 ms, 0 errors |
| 1 800 req/s, 10 % signed-in members | p95 29 ms, 0 errors |
| 3 500 req/s, visitors only | p95 56 ms, median 0.2 ms, 0 errors |

The load generator and the stack share the machine, so these figures are a floor, not a ceiling.
Signed-in members are not served by the gateway's cache: each of their requests costs the 7–12 ms
above, so they are what limits the rate on one server.

### Known limits

- One server, one SQLite file. Reads scale with the cores; writes (an edit) are serialised, which is
  fine for a wiki.
- Pages of signed-in members are built for each request (~8 ms of CPU). The next step, if it is ever
  needed, is to cache the content block of a page and keep only the frame per member.
- A change shows at most `PUBLIC_CACHE_SECONDS` late for visitors who are not signed in.
