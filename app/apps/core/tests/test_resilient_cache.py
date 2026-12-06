from unittest import mock

from django.test import SimpleTestCase

from core import cache as cache_module
from core.cache import ResilientRedisCache


class CacheThatIsDownTests(SimpleTestCase):
    """A cache that does not answer slows the site down; it must never take it down."""

    def setUp(self):
        cache_module._paused_until = 0.0
        self.addCleanup(setattr, cache_module, "_paused_until", 0.0)
        # Nothing listens there: every operation fails at once.
        self.cache = ResilientRedisCache(
            "redis://127.0.0.1:1/0",
            {"OPTIONS": {"socket_connect_timeout": 0.1, "socket_timeout": 0.1}},
        )

    def test_reading_is_a_miss(self):
        self.assertIsNone(self.cache.get("k"))
        self.assertEqual(self.cache.get("k", "default"), "default")
        self.assertEqual(self.cache.get_many(["a", "b"]), {})
        self.assertFalse(self.cache.has_key("k"))

    def test_writing_is_dropped(self):
        self.cache.set("k", 1)
        self.cache.set_many({"a": 1})
        self.cache.delete("k")
        self.cache.delete_many(["a"])
        self.cache.clear()

    def test_a_lock_is_never_taken(self):
        # ``add`` is how the sign-in rate limit locks: "already there" is the safe answer.
        self.assertFalse(self.cache.add("lock", 1))

    def test_a_counter_says_it_cannot_count(self):
        with self.assertRaises(ValueError):
            self.cache.incr("n")

    def test_after_a_failure_it_is_left_alone_for_a_while(self):
        self.assertIsNone(self.cache.get("k"))  # fails, and starts the pause
        with mock.patch.object(
            self.cache._cache, "get_client", side_effect=AssertionError("asked")
        ):
            # Not even tried: a hanging cache would cost a timeout for each of these.
            self.assertIsNone(self.cache.get("k"))
            self.cache.set("k", 1)
            self.assertFalse(self.cache.add("lock", 1))
            with self.assertRaises(ValueError):
                self.cache.incr("n")
        cache_module._paused_until = 0.0  # the pause is over: it tries again
        with (
            mock.patch.object(
                self.cache._cache, "get_client", side_effect=AssertionError("asked")
            ),
            self.assertRaises(AssertionError),
        ):
            self.cache.get("k")
