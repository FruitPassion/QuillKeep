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

After (shared cache = Valkey; measured again on 17 December 2026, the queries are those of the
first request):

| view | not signed in | member | staff | HTML |
|---|---|---|---|---|
| home | 19 queries, 9 ms | 23 queries, 11 ms | 16 queries, 12 ms | 20–37 KB |
| page | 9 queries, 10 ms | 11 queries, 12 ms | 11 queries, 12 ms | 29–43 KB |
| folder | 10 queries, 9 ms | 11 queries, 11 ms | 11 queries, 11 ms | 30–42 KB |
| search | 3 queries, 16 ms | 4 queries, 18 ms | 4 queries, 20 ms | 25–34 KB |
| campaign | 3 queries, 5 ms | 4 queries, 6 ms | 4 queries, 6 ms | 26–35 KB |
| preview (JSON) | 1 query, 2 ms | 3 queries, 2 ms | 2 queries, 2 ms | – |

The number of queries no longer depends on the number of pages (it is tested:
`pages/tests/test_performance.py`).

A page shows more than at the first measure (7–8 ms on 2 December): what links to it, the sessions
that mention it, its unlinked mentions, its place on a map, the marks of the reader. Asked of the
database on each request, these had brought a member's page to 15 ms. Now the links of the whole
wiki are kept as one index (read in two queries, under the versions of the pages and of the links),
so are the sessions that link to each page, the unlinked mentions are counted only for staff, and
the version of the instance settings is read once per request: 11–12 ms, and twice as many member
pages per second on the same server (see *Sizing*).

### Whole stack (`load.js`, k6 on the same machine, 817 different pages)

| Load | Result |
|---|---|
| 1 000 req/s, 10 % signed-in members | p95 17 ms, 0 errors |
| 1 800 req/s, 10 % signed-in members | p95 29 ms, 0 errors |
| 3 500 req/s, visitors only | p95 56 ms, median 0.2 ms, 0 errors |

The load generator and the stack share the machine, so these figures are a floor, not a ceiling.
Signed-in members are not served by the gateway's cache: each of their requests costs the 10–12 ms
above, so they are what limits the rate on one server. (Measured on 2 December 2026.)

### Known limits

- One server, one SQLite file. Reads scale with the cores; writes (an edit) are serialised, which is
  fine for a wiki.
- Pages of signed-in members are built for each request (~12 ms of CPU). The next step, if it is ever
  needed, is to cache the content block of a page and keep only the frame per member.
- A change shows at most `PUBLIC_CACHE_SECONDS` late for visitors who are not signed in.

## Sizing

What size of server for how many pages and people: the figures behind the *Requirements* of the
README, measured in December 2026 with the production image and compose file.

**Method.** A wiki filled by `seed_perf` (1 000 pages and 50 accounts, 5 000 and 10 000, 20 000 and
2 000), the three containers pinned with `cpuset` to 1, 2 or 4 threads of a 6-core machine at
4.3 GHz (2 threads = one core, as a cloud vCPU pair usually is), so gunicorn starts 3, 5 or 8
workers. The load comes from the other cores at a steady rate: signed-in members, each request with
one of 200 sessions drawn at random, on pages drawn among those visible to everyone; latency counted
from when the request was due, after a warm-up.

| Threads (workers) | 1 (3) | 2 (5) | 4 (8) |
|---|---|---|---|
| Member pages per second, p95 under ~200 ms | 45–55 | 60–75 | 120–150 |
| Memory under load, 5 000 pages (application + gateway + cache) | 0.4 GB | 0.6 GB | 0.8 GB |
| Memory under load, 20 000 pages | 0.6 GB | | 1.1 GB |

- **Members.** Past the rates above, the queue grows quickly (1 thread: p95 0.12 s at 45 pages/s,
  0.2 s at 55, 0.5 s at 65, 7 s at 80). The rates are those of the wiki of 5 000 pages. The size of
  the wiki does not change them: before the indexes described in *Results* (when the rates were
  about half these), the three wikis gave the same ones.
- **Visitors who are not signed in** are served by the gateway: 20 000 requests/s on one thread
  (`ab`, 60 connections, p95 25 ms). A page whose copy is too old is served once more while one
  request refreshes it, so they almost never reach the application.
- **Memory.** About 100 MB per worker with 5 000 pages, 120 MB with 20 000 (the map of the wiki is
  in memory; the index of the links adds little: 6 KB for the 914 links of the wiki of 5 000
  pages); the gateway takes 50 to 70 MB. The cache filled its 128 MB with 20 000 pages and
  started dropping entries: raise `CACHE_MEMORY` for a wiki that big.
- **Disk.** The database of the test took 8 MB for 1 000 pages and 50 accounts, 50 MB for 5 000
  pages and 10 000 accounts. Uploads come on top, and the automatic backup keeps `BACKUP_KEEP`
  copies of both.
- **Start.** With 20 000 pages on one thread, the application answers about a minute after
  `docker compose up` (checks, static files, warm-up of the map of the wiki).
- **Build.** Compiling the front end takes about 550 MB of memory at its peak.

From pages per second to people: a member opens a page every 20 to 60 seconds, so one page per
second is 20 to 60 members reading at the same time. The README counts 30 s and halves the rates,
for a server core slower than the one of the test.
