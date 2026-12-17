"""What the "Instance status" admin page shows: facts about this deployment, no secret values.

``collect`` returns plain data (sections of rows); the template only displays it.
"""

import os
import platform
import runpy
import shutil
import time
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import django
from django.conf import settings
from django.core.cache import cache
from django.db import connection, reset_queries
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from setup.themes import get_theme

OK, WARN, INFO = "ok", "warn", "info"
LOW_DISK_RATIO = 0.10
BIG_WAL = 256 * 1024 * 1024  # a log this big is not being folded back into the database
SLOW_CACHE_MS = 20
SLOW_BUILD_MS = 1500  # building what the cache holds, from nothing
STALE_BACKUP = 7 * 86400  # the newest backup, of any kind, is older than this: say so
AUTO_BACKUP_LATE = (
    2 * 86400
)  # the automatic backup is on, yet its copy is older than this


@dataclass
class Row:
    label: str
    value: str
    level: str = INFO
    hint: str = ""


@dataclass
class Section:
    title: str
    rows: list = field(default_factory=list)

    def add(self, label, value, level=INFO, hint=""):
        self.rows.append(Row(str(label), str(value), level, str(hint)))


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


def app_version() -> str:
    """``APP_VERSION`` from the environment, else the version of pyproject.toml."""
    if configured := os.environ.get("APP_VERSION"):
        return configured
    for directory in (Path(settings.BASE_DIR), Path(settings.BASE_DIR).parent):
        candidate = directory / "pyproject.toml"
        if candidate.is_file():
            try:
                return tomllib.loads(candidate.read_text())["project"]["version"]
            except (OSError, KeyError, tomllib.TOMLDecodeError):
                continue
    return _("unknown")


def folder_stats(path: Path) -> tuple[int, int]:
    """(number of files, total size) under ``path``."""
    count = size = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                size += os.path.getsize(os.path.join(root, name))
            except OSError:
                continue
            count += 1
    return count, size


def search_index_counts() -> tuple[int | None, int]:
    """(documents in the search index, pages that should be in it)."""
    from django.db import DatabaseError

    from pages import search

    expected = search.indexable_pages().count() * len(search.indexed_languages())
    try:
        indexed = search.count()
    except DatabaseError:  # a missing or unreadable index is reported, not raised
        indexed = None
    return indexed, expected


def _software(section, config):
    section.add(_("Version"), app_version())
    section.add("Python", platform.python_version())
    section.add("Django", django.get_version())
    if settings.DEBUG:
        section.add(
            "DEBUG",
            _("on"),
            WARN,
            _("Debug mode shows internal details to visitors: turn it off."),
        )
    else:
        section.add("DEBUG", _("off"), OK)


def _instance(section, config):
    from setup.models import InstanceSettings

    section.add(_("Name"), config.site_name)
    section.add(_("Theme"), get_theme(config.theme).label)
    for issue in config.theme_issues:
        section.add(_("Colours"), issue, WARN)
    https = settings.SITE_URL.startswith("https://")
    if https or not config.public_read:
        section.add("SITE_URL", settings.SITE_URL, OK)
    else:
        section.add(
            "SITE_URL",
            settings.SITE_URL,
            WARN,
            _("A public wiki should be served over HTTPS (https:// in SITE_URL)."),
        )
    row = InstanceSettings.objects.filter(pk=1).first()
    section.add(
        _("Set up on"),
        (
            row.setup_completed_at.strftime("%Y-%m-%d %H:%M")
            if row and row.setup_completed_at
            else "-"
        ),
    )
    section.add(_("Registration"), config.registration_mode)
    section.add(_("Public wiki"), _("yes") if config.public_read else _("no"))
    modules = [
        name
        for name, on in (
            (_("Campaigns"), config.campaigns_enabled),
            (_("Calendar"), config.calendar_enabled),
            (_("Maps"), config.maps_enabled),
            (_("Wiki health"), config.health_enabled),
            (_("Connection graph"), config.network_enabled),
            (_("Import and export"), config.exchange_enabled),
            (_("Multilingual"), config.multilingual_enabled),
            (_("Discord announcements"), config.announcements_enabled),
        )
        if on
    ]
    section.add(_("Modules"), ", ".join(modules) or "-")
    section.add(_("Site language"), config.default_language)


def _database(section, config, deep):
    from django.contrib.auth import get_user_model

    from campaigns.models import Session
    from pages.models import Page

    path = Path(settings.DATABASES["default"]["NAME"])
    size = path.stat().st_size if path.exists() else 0
    wal = Path(f"{path}-wal")
    wal_size = wal.stat().st_size if wal.exists() else 0
    section.add(_("File"), path.name)
    section.add(_("Size"), human_size(size))
    if wal_size:
        section.add(
            _("Write-ahead log"),
            human_size(wal_size),
            WARN if wal_size > BIG_WAL else INFO,
            _("The log keeps growing: a long read may be blocking its checkpoint.")
            if wal_size > BIG_WAL
            else "",
        )
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode")
        mode = cursor.fetchone()[0]
    section.add(
        _("Journal mode"),
        mode,
        OK if mode == "wal" else WARN,
        "" if mode == "wal" else _("Several workers expect the WAL mode."),
    )
    section.add(_("Pages"), Page.objects.count())
    section.add(_("Sessions"), Session.objects.count())
    section.add(_("Users"), get_user_model().objects.count())
    if deep:
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA quick_check")
            verdict = cursor.fetchone()[0]
        section.add(
            _("Integrity check"),
            verdict,
            OK if verdict == "ok" else WARN,
            "" if verdict == "ok" else _("Restore the latest backup."),
        )


def server_processes() -> tuple[int, int] | None:
    """(workers, threads per worker) as gunicorn.conf.py decides them; ``None`` outside the image."""
    path = Path(settings.BASE_DIR) / "gunicorn.conf.py"
    if not path.is_file():
        return None
    try:
        conf = runpy.run_path(str(path))
        return int(conf["workers"]), int(conf["threads"])
    except Exception:  # a status page never fails because of what it reports
        return None


def cache_probe() -> tuple[bool, float]:
    """(does the cache give back what it was given, milliseconds for the round trip)."""
    token = f"{time.time_ns()}"
    started = time.perf_counter()
    cache.set("status:probe", token, 30)
    answered = cache.get("status:probe") == token
    return answered, (time.perf_counter() - started) * 1000


def cache_server_info() -> dict | None:
    """What a Redis/Valkey server says about itself; ``None`` for any other cache."""
    try:
        client = cache._cache.get_client()  # redis cache backend of Django
        return client.info()
    except Exception:
        return None


def _performance(section, config, deep):
    from pages import access, nav

    backend = settings.CACHES["default"]["BACKEND"]
    shared = "redis" in backend.lower()
    answered, millis = cache_probe()
    kind = "Valkey / Redis" if shared else _("database")
    if not answered:
        section.add(
            _("Cache"),
            f"{kind}: " + _("no answer"),
            WARN,
            _(
                "The site works without it, but slowly. Check the cache service (CACHE_URL)."
            ),
        )
    elif millis > SLOW_CACHE_MS:
        section.add(
            _("Cache"),
            f"{kind}, {millis:.1f} ms",
            WARN,
            _("The cache answers slowly: is it on the same machine or network?"),
        )
    else:
        section.add(_("Cache"), f"{kind}, {millis:.1f} ms", OK)
    if not shared:
        section.add(
            "CACHE_URL",
            _("not set"),
            INFO,
            _(
                "The database is the cache. A Valkey service (see docker-compose.yml) is much "
                "faster when several people read at once."
            ),
        )
    elif answered and (info := cache_server_info()):
        used, limit = info.get("used_memory", 0), info.get("maxmemory", 0)
        memory = human_size(used) + (f" / {human_size(limit)}" if limit else "")
        section.add(_("Cache memory"), memory)
        hits, misses = info.get("keyspace_hits", 0), info.get("keyspace_misses", 0)
        if hits + misses:
            section.add(_("Cache hits"), f"{hits / (hits + misses):.0%}")
        evicted = info.get("evicted_keys", 0)
        section.add(
            _("Entries dropped for lack of memory"),
            evicted,
            WARN if evicted else OK,
            _("Raise CACHE_MEMORY: what is dropped has to be computed again.")
            if evicted
            else "",
        )
    processes = server_processes()
    if processes:
        workers, threads = processes
        section.add(
            _("Workers"),
            f"{workers} × {threads} " + _("threads"),
            INFO,
            _("WEB_CONCURRENCY and WEB_THREADS change them."),
        )
    persistent = settings.DATABASES["default"].get("CONN_MAX_AGE") != 0
    section.add(
        _("Database connections"),
        _("kept open") if persistent else _("opened for each request"),
        OK if persistent else INFO,
    )
    seconds = getattr(settings, "PUBLIC_CACHE_SECONDS", 0)
    section.add(
        _("Pages kept for visitors who are not signed in"),
        f"{seconds} s" if seconds else _("not kept"),
        OK if seconds else INFO,
        ""
        if seconds
        else _("PUBLIC_CACHE_SECONDS=10 lets the gateway absorb a crowd."),
    )
    known = len(nav.structure()["parent"])
    section.add(_("Pages known to the navigation"), known)
    if deep:
        # What the first request after a change costs: the access map and the navigation
        # built from nothing (the real caches are left alone).
        reset_queries()
        started = time.perf_counter()
        access._compute(None, "anon")
        nav._build_structure()
        millis = (time.perf_counter() - started) * 1000
        section.add(
            _("Rebuilding the access map and the navigation"),
            f"{millis:.0f} ms",
            OK if millis < SLOW_BUILD_MS else WARN,
            "" if millis < SLOW_BUILD_MS else _("A very large wiki: give it more CPU."),
        )


def _files(section, config):
    data_dir = Path(settings.DATA_DIR)
    count, size = folder_stats(Path(settings.MEDIA_ROOT))
    section.add(_("Uploaded files"), f"{count} ({human_size(size)})")
    usage = shutil.disk_usage(data_dir)
    free_ratio = usage.free / usage.total if usage.total else 1
    section.add(
        _("Free disk space"),
        f"{human_size(usage.free)} ({free_ratio:.0%})",
        OK if free_ratio >= LOW_DISK_RATIO else WARN,
        "" if free_ratio >= LOW_DISK_RATIO else _("The disk is almost full."),
    )


def _backup(section, config):
    from setup import backup

    state = backup.last_backups()
    newest = state.newest_ts

    def date(ts):
        return f"{datetime.fromtimestamp(ts):%Y-%m-%d %H:%M}" if ts else "-"

    stale = newest is None or time.time() - newest > STALE_BACKUP
    section.add(
        _("Last backup"),
        date(newest) if newest else _("never"),
        WARN if stale else OK,
        _(
            "Download one from this page, or turn on the automatic backup in the settings."
        )
        if stale
        else "",
    )
    saved = date(state.saved_ts)
    if state.saved_ts:
        saved += f" ({human_size(state.saved_size)})"
    section.add(_("Copy kept on the server"), saved)
    section.add(_("Last download"), date(state.downloaded_ts))
    late = (
        config.auto_backup
        and state.saved_ts is not None
        and time.time() - state.saved_ts > AUTO_BACKUP_LATE
    )
    section.add(
        _("Automatic backup"),
        _("every day, %(count)s kept") % {"count": settings.BACKUP_KEEP}
        if config.auto_backup
        else _("off"),
        WARN if late else INFO,
        _(
            "The latest copy is older than two days: look at the logs of the application."
        )
        if late
        else "",
    )


def _search(section, config):
    indexed, expected = search_index_counts()
    if indexed is None:
        section.add(
            _("Search index"),
            _("unreadable"),
            WARN,
            _("Rebuild it: manage.py rebuild_index"),
        )
    elif indexed != expected:
        section.add(
            _("Search index"),
            f"{indexed} / {expected}",
            WARN,
            _(
                "Some pages are missing from the search. Rebuild it: manage.py rebuild_index"
            ),
        )
    else:
        section.add(_("Search index"), f"{indexed} / {expected}", OK)


def _access(section, config):
    from accounts.models import Invitation

    smtp = settings.EMAIL_CONFIGURED
    section.add(
        _("E-mail"),
        "SMTP" if smtp else _("console (nothing is sent)"),
        OK if smtp else INFO,
    )
    section.add("EMAIL_VERIFICATION", settings.ACCOUNT_EMAIL_VERIFICATION)
    section.add(
        "Discord",
        _("configured") if config.discord_configured else _("not configured"),
    )
    if config.registration_mode == "invite":
        section.add(_("Valid invitations"), Invitation.objects.valid().count())


def _forced(section, config):
    if not config.locked:
        section.add(_("Fixed by the environment"), _("nothing"))
        return
    for name, variable in sorted(config.locked.items()):
        section.add(name, variable)  # the name of the variable, never its value


def collect(config, deep=False) -> list[Section]:
    """The sections of the page. ``deep`` adds the checks that take a while."""
    sections = [
        (gettext_lazy("Software"), lambda s: _software(s, config)),
        (gettext_lazy("Instance"), lambda s: _instance(s, config)),
        (gettext_lazy("Database"), lambda s: _database(s, config, deep)),
        (gettext_lazy("Files"), lambda s: _files(s, config)),
        (gettext_lazy("Backup"), lambda s: _backup(s, config)),
        (gettext_lazy("Search"), lambda s: _search(s, config)),
        (gettext_lazy("Performance"), lambda s: _performance(s, config, deep)),
        (gettext_lazy("Sign-in and e-mail"), lambda s: _access(s, config)),
        (gettext_lazy("Fixed by the environment"), lambda s: _forced(s, config)),
    ]
    built = []
    for title, fill in sections:
        section = Section(str(title))
        fill(section)
        built.append(section)
    return built


def alerts(sections) -> list[Row]:
    return [row for section in sections for row in section.rows if row.level == WARN]
