"""Backup of an instance while it runs, and its restoration.

An instance is its ``DATA_DIR``: the SQLite database, the uploaded files (``media/``) and the
secret key. The database is copied with ``VACUUM INTO``, which reads one consistent snapshot
without blocking the writers (the database is in WAL mode); the rest is added to the archive as it
is. The archive has the layout of ``DATA_DIR``, so restoring it is extracting it.

Three ways to get one: streamed to the browser (``stream_archive``: nothing is kept on the
server), a copy in ``DATA_DIR/backups/`` (``create_backup``: the ``backup`` command and the
scheduler below), and ``restore_archive`` to put one back (the ``restore`` command).

A backup holds everything: the accounts, the GM notes and the secret key. The copies are private to
the user of the server (modes 0700 / 0600) and sit outside ``MEDIA_ROOT``, so that the gateway
never serves them.
"""

import contextlib
import fcntl
import json
import logging
import os
import random
import shutil
import sqlite3
import tarfile
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connections

log = logging.getLogger(__name__)

DB_NAME = "db.sqlite3"
BACKUP_DIR_NAME = "backups"
PREFIX = "quillkeep-"  # the copies that are rotated
SAFETY_PREFIX = "before-restore-"  # the copy a restoration takes first: never rotated
SUFFIX = ".tar.gz"
STATE_FILE = "last.json"
LOCK_FILE = ".lock"
STAGING_PREFIX = ".restore-"
SNAPSHOT_PREFIX = ".snapshot-"

DUE_AFTER = 24 * 3600  # a copy is made when the newest one is older than this
CHECK_EVERY = 3600
CHUNK = 64 * 1024

# What is not part of an archive, by name in DATA_DIR: the database is replaced by its snapshot,
# the backups do not hold themselves, and the setup token is only valid for the instance it was
# printed for.
_EXCLUDED = {
    DB_NAME,
    f"{DB_NAME}-wal",
    f"{DB_NAME}-shm",
    f"{DB_NAME}-journal",
    BACKUP_DIR_NAME,
    "setup_token",
}


class BackupError(Exception):
    """A backup or a restoration that cannot be done; the message says why."""


def human_size(size: int) -> str:
    from setup.status import human_size as _human_size

    return _human_size(size)


def data_dir() -> Path:
    return Path(settings.DATA_DIR)


def database_path() -> Path:
    return Path(settings.DATABASES["default"]["NAME"])


def backup_dir(data: Path | None = None) -> Path:
    path = (data or data_dir()) / BACKUP_DIR_NAME
    if not path.exists():
        path.mkdir(parents=True)
        path.chmod(0o700)
    return path


# ---------------------------------------------------------------- the archive


def snapshot_database(db_path: Path, destination: Path) -> None:
    """A consistent copy of the database, taken while the application writes to it."""
    connection = sqlite3.connect(db_path, timeout=20, isolation_level=None)
    try:
        connection.execute("VACUUM INTO ?", (str(destination),))
    finally:
        connection.close()


def _files_of(data: Path):
    """``(path, name in the archive)`` of what is kept besides the database, folders first."""
    for root, folders, files in os.walk(data):
        relative = Path(root).relative_to(data)
        if relative == Path("."):
            folders[:] = sorted(
                f
                for f in folders
                if f not in _EXCLUDED and not f.startswith(STAGING_PREFIX)
            )
            files = [f for f in files if f not in _EXCLUDED]
        else:
            folders.sort()
        for name in [*folders, *sorted(files)]:
            path = Path(root) / name
            if path.is_symlink():
                continue  # a link could point outside the data: not followed, not kept
            yield path, str(relative / name)


def write_archive(out, data: Path | None = None, db_path: Path | None = None) -> None:
    """Writes the archive (a gzipped tar) to the binary file ``out``, as a stream."""
    data = data or data_dir()
    db_path = db_path or database_path()
    with tempfile.TemporaryDirectory(
        dir=backup_dir(data), prefix=SNAPSHOT_PREFIX
    ) as scratch:
        snapshot = Path(scratch) / DB_NAME
        snapshot_database(db_path, snapshot)
        with tarfile.open(fileobj=out, mode="w|gz", compresslevel=6) as tar:
            tar.add(snapshot, arcname=DB_NAME, recursive=False)
            for path, name in _files_of(data):
                try:
                    tar.add(path, arcname=name, recursive=False)
                except FileNotFoundError:
                    continue  # deleted while the archive was made


def stream_archive(data: Path | None = None, db_path: Path | None = None, on_done=None):
    """The archive as chunks of bytes, for a response: made while it is sent, so that nothing is
    kept in memory nor on the disk. ``on_done`` is called once everything has been sent.

    A thread writes into a pipe that this generator reads. If the reader goes away (the browser
    closed the download), the writer gets a broken pipe and stops.
    """
    read_fd, write_fd = os.pipe()
    problems: list[BaseException] = []

    def produce():
        try:
            with os.fdopen(write_fd, "wb") as out:
                write_archive(out, data, db_path)
        except BrokenPipeError:
            pass
        except BaseException as exc:  # noqa: BLE001 - reported to the reader, below
            problems.append(exc)
            log.exception("The backup could not be made")

    writer = threading.Thread(target=produce, name="backup-stream", daemon=True)
    writer.start()
    try:
        with os.fdopen(read_fd, "rb") as reader:
            while chunk := reader.read1(CHUNK):
                yield chunk
    finally:
        writer.join(timeout=30)
    if problems:
        # The archive is cut short: the connection is dropped rather than closed as if all was well.
        raise BackupError("The backup could not be completed") from problems[0]
    if on_done:
        on_done()


# ---------------------------------------------------------------- the copies on the server


def _read_state(data: Path) -> dict:
    try:
        return json.loads((backup_dir(data) / STATE_FILE).read_text())
    except (OSError, ValueError):
        return {}


def record(kind: str, data: Path | None = None) -> None:
    """Remembers when a backup of this ``kind`` ("download") was last made."""
    data = data or data_dir()
    state = _read_state(data)
    state[kind] = time.time()
    target = backup_dir(data) / STATE_FILE
    scratch = target.with_suffix(".tmp")
    scratch.write_text(json.dumps(state))
    os.replace(scratch, target)


def _copies(data: Path, prefix: str = PREFIX) -> list[Path]:
    """The copies kept on the server, the newest first."""
    found = [
        p
        for p in backup_dir(data).iterdir()
        if p.name.startswith(prefix) and p.name.endswith(SUFFIX)
    ]
    return sorted(found, key=lambda p: p.name, reverse=True)


@dataclass
class BackupState:
    saved_ts: float | None = None
    saved_size: int = 0
    downloaded_ts: float | None = None
    copies: int = 0

    @staticmethod
    def _date(ts):
        return datetime.fromtimestamp(ts) if ts else None

    @property
    def saved_at(self):
        return self._date(self.saved_ts)

    @property
    def downloaded_at(self):
        return self._date(self.downloaded_ts)

    @property
    def newest_ts(self):
        return max(filter(None, (self.saved_ts, self.downloaded_ts)), default=None)


def last_backups(data: Path | None = None) -> BackupState:
    data = data or data_dir()
    copies = _copies(data)
    state = BackupState(
        copies=len(copies), downloaded_ts=_read_state(data).get("download")
    )
    if copies:
        stat = copies[0].stat()
        state.saved_ts, state.saved_size = stat.st_mtime, stat.st_size
    return state


def create_backup(
    keep: int | None = None,
    data: Path | None = None,
    db_path: Path | None = None,
    prefix: str = PREFIX,
) -> Path:
    """Writes a copy into ``DATA_DIR/backups/`` and keeps the ``keep`` newest ones.

    ``keep`` defaults to ``BACKUP_KEEP``; ``None`` with another ``prefix`` rotates nothing.
    """
    data = data or data_dir()
    backups = backup_dir(data)
    name = f"{prefix}{datetime.now():%Y%m%d-%H%M%S}{SUFFIX}"
    final = backups / name
    part = backups / f"{name}.part"
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            write_archive(out, data, db_path)
        os.replace(part, final)
    except BaseException:
        with contextlib.suppress(OSError):
            part.unlink()
        raise
    if prefix == PREFIX:
        keep = settings.BACKUP_KEEP if keep is None else keep
        for old in _copies(data)[max(keep, 1) :]:
            old.unlink(missing_ok=True)
    return final


# ---------------------------------------------------------------- the scheduler


def run_if_due(data: Path | None = None, db_path: Path | None = None) -> Path | None:
    """Makes a copy if the automatic backup is on and the newest copy is more than a day old.

    Every worker runs this; the lock lets only one of them do the work.
    """
    from setup.services import get_instance_settings

    if not get_instance_settings().auto_backup:
        return None
    data = data or data_dir()
    with open(backup_dir(data) / LOCK_FILE, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None  # another worker is on it
        newest = last_backups(data).saved_ts
        if newest and time.time() - newest < DUE_AFTER:
            return None
        return create_backup(data=data, db_path=db_path)


_scheduler_started = False


def start_scheduler(
    interval: int = CHECK_EVERY, first_delay: float | None = None
) -> None:
    """Starts the thread that makes the daily copy (see ``run_if_due``). Once per process: called
    by each gunicorn worker after the fork, since a thread does not survive it."""
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True

    def loop():
        # Not all together when the workers start, nor right at the start of the site.
        time.sleep(random.uniform(60, 300) if first_delay is None else first_delay)
        while True:
            try:
                if path := run_if_due():
                    log.info("Automatic backup: %s", path.name)
            except Exception:
                log.exception("The automatic backup failed")
            finally:
                connections.close_all()
            time.sleep(interval)

    threading.Thread(target=loop, name="backup-scheduler", daemon=True).start()


# ---------------------------------------------------------------- restoration


def _check_database(path: Path) -> None:
    try:
        connection = sqlite3.connect(path)
        try:
            verdict = connection.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            connection.close()
    except sqlite3.DatabaseError as exc:
        raise BackupError(f"The database of the archive is damaged: {exc}") from exc
    if verdict != "ok":
        raise BackupError(f"The database of the archive is damaged: {verdict}")
    if "django_migrations" not in tables:
        raise BackupError("The database of the archive is not the one of an instance.")


def restore_archive(
    archive: Path, data: Path | None = None, db_path: Path | None = None
) -> Path | None:
    """Replaces the content of ``DATA_DIR`` (except ``backups/``) by the archive.

    The application must not be running. Nothing is touched before the archive has been read in
    full, its database checked, and a copy of the current data (``before-restore-*``) made.
    Returns that copy (None when there was no database yet).
    """
    data = data or data_dir()
    archive = Path(archive)
    if not archive.is_file():
        raise BackupError(f"No such file: {archive}")
    staging = Path(tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=data))
    try:
        try:
            with tarfile.open(archive, "r:gz") as tar:
                tar.extractall(staging, filter="data")
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise BackupError(f"This is not a usable backup: {exc}") from exc
        if not (staging / DB_NAME).is_file():
            raise BackupError(
                f"This is not a backup of an instance: no {DB_NAME} in it."
            )
        _check_database(staging / DB_NAME)

        db_path = db_path or database_path()
        safety = None
        if db_path.exists():
            safety = create_backup(data=data, db_path=db_path, prefix=SAFETY_PREFIX)

        for entry in data.iterdir():
            if entry.name == BACKUP_DIR_NAME or entry == staging:
                continue
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        for entry in staging.iterdir():
            if entry.name == BACKUP_DIR_NAME:
                continue  # the copies of this server are not replaced by those of another
            shutil.move(entry, data / entry.name)
        return safety
    finally:
        shutil.rmtree(staging, ignore_errors=True)
