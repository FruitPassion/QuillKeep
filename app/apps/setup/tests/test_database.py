import logging
import tempfile
from pathlib import Path

from django.core.cache import cache, caches
from django.db import connection
from django.db.backends.sqlite3.base import DatabaseWrapper
from django.test import SimpleTestCase, TestCase

from setup.logs import HideHealthChecks, install


class SharedCacheTests(TestCase):
    """The default cache lives in the database, so that every worker sees the same one."""

    def test_the_default_cache_is_the_database_cache(self):
        self.assertEqual(
            type(caches["default"]).__module__, "django.core.cache.backends.db"
        )

    def test_it_works_and_add_is_atomic(self):
        # allauth takes its locks with add(): only one caller may win.
        self.assertTrue(cache.add("lock", True, timeout=30))
        self.assertFalse(cache.add("lock", True, timeout=30))
        cache.set("counter", [1, 2, 3], 30)
        self.assertEqual(cache.get("counter"), [1, 2, 3])
        cache.delete("lock")
        self.assertTrue(cache.add("lock", True, timeout=30))


class SqliteTuningTests(SimpleTestCase):
    def test_a_database_file_is_opened_in_wal_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            settings_dict = {**connection.settings_dict, "NAME": Path(folder) / "x.db"}
            wrapper = DatabaseWrapper(settings_dict, alias="wal-check")
            try:
                with wrapper.cursor() as cursor:
                    cursor.execute("PRAGMA journal_mode")
                    self.assertEqual(cursor.fetchone()[0], "wal")
                    cursor.execute("PRAGMA synchronous")
                    self.assertEqual(cursor.fetchone()[0], 1)  # NORMAL
            finally:
                wrapper.close()

    def test_waits_for_a_lock_instead_of_failing(self):
        from django.conf import settings

        options = settings.DATABASES["default"]["OPTIONS"]
        self.assertGreaterEqual(options["timeout"], 10)
        self.assertEqual(options["transaction_mode"], "IMMEDIATE")


class HealthCheckLogTests(SimpleTestCase):
    def record(self, message):
        return logging.LogRecord(
            "django.server", logging.INFO, "", 0, message, (), None
        )

    def test_the_filter_drops_health_checks_only(self):
        hide = HideHealthChecks()
        self.assertFalse(hide.filter(self.record('"GET /healthz HTTP/1.0" 200 16')))
        self.assertTrue(hide.filter(self.record('"GET /fr/calendar/ HTTP/1.1" 200 5')))

    def test_it_is_installed_once_on_the_development_server_log(self):
        install()
        filters = logging.getLogger("django.server").filters
        self.assertEqual(sum(isinstance(f, HideHealthChecks) for f in filters), 1)
