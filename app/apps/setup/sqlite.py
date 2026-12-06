"""SQLite settings applied to every new connection."""

from django.db.backends.signals import connection_created
from django.dispatch import receiver


@receiver(connection_created)
def tune_sqlite(sender, connection, **kwargs):
    if connection.vendor != "sqlite":
        return
    cursor = connection.cursor()
    # WAL: readers do not wait for the writer. Persistent in the file, harmless to repeat.
    # (An in-memory database, as in the tests, answers "memory": nothing to do.)
    cursor.execute("PRAGMA journal_mode=WAL")
    # Safe with WAL (a power cut can lose the last transactions, never corrupt the file).
    cursor.execute("PRAGMA synchronous=NORMAL")
    # The file is read through memory mapping (shared between the workers, by the system cache)
    # rather than copied into each connection; the per-connection cache stays small because
    # there is one connection per thread.
    cursor.execute("PRAGMA mmap_size=268435456")
    cursor.execute("PRAGMA cache_size=-8000")
    cursor.execute("PRAGMA temp_store=MEMORY")
    # Refreshes the statistics of the query planner when they are stale (cheap, and kept up to
    # date for the connections that stay open for long).
    cursor.execute("PRAGMA optimize=0x10002")
