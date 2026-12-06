"""A shared cache that never takes the site down.

The cache (Valkey, see ``CACHE_URL``) only makes things faster: when it does not answer, a read is
a miss and a write is dropped, so the page is built the slow way instead of failing. The problem is
logged once every few seconds, not on each request.
"""

import functools
import logging
import time

from django.core.cache.backends.redis import RedisCache, RedisCacheClient

try:  # redis-py is a dependency, but the import must not be what breaks a start
    from redis.exceptions import RedisError
except ImportError:  # pragma: no cover
    RedisError = OSError

logger = logging.getLogger(__name__)

_LOG_EVERY = 30  # seconds
# After a failure the cache is left alone for a few seconds: when it hangs, asking it again on
# every one of the ten reads of a page would cost ten timeouts per page, and the site would be
# slower than without any cache. Then one request tries again.
_PAUSE = 5  # seconds
_last_log = 0.0
_paused_until = 0.0


def _paused() -> bool:
    return time.monotonic() < _paused_until


def _failed(method: str, exc: Exception) -> None:
    global _last_log, _paused_until
    now = time.monotonic()
    _paused_until = now + _PAUSE
    if now - _last_log > _LOG_EVERY:
        _last_log = now
        logger.warning(
            "Cache unavailable (%s): %s: %s", method, type(exc).__name__, exc
        )


def _fail_open(method_name, fallback):
    def decorator(method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            if _paused():
                return fallback(*args, **kwargs)
            try:
                return method(self, *args, **kwargs)
            except (RedisError, OSError) as exc:
                _failed(method_name, exc)
                return fallback(*args, **kwargs)

        return wrapper

    return decorator


def _default(key, default=None, *args, **kwargs):
    return default


class _ReusedClientCache(RedisCacheClient):
    """Django builds a new ``redis.Redis`` object for every single operation; it is safe to share
    one (the connections are in the pool), and a page asks the cache ten times."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        make, clients = self._client, {}

        def reuse(connection_pool):
            client = clients.get(id(connection_pool))
            if client is None:
                client = clients[id(connection_pool)] = make(
                    connection_pool=connection_pool
                )
            return client

        self._client = reuse


class ResilientRedisCache(RedisCache):
    """``RedisCache`` where an unreachable server means a miss, not an error."""

    def __init__(self, server, params):
        super().__init__(server, params)
        self._class = _ReusedClientCache

    @_fail_open("get", _default)
    def get(self, key, default=None, version=None):
        return super().get(key, default, version)

    @_fail_open("get_many", lambda keys, *a, **k: {})
    def get_many(self, keys, version=None):
        return super().get_many(keys, version)

    @_fail_open("set", lambda *a, **k: None)
    def set(self, key, value, timeout=None, version=None):
        return super().set(key, value, timeout, version)

    @_fail_open("set_many", lambda data, *a, **k: list(data))
    def set_many(self, data, timeout=None, version=None):
        return super().set_many(data, timeout, version)

    # ``add`` is a lock for the callers (the sign-in rate limit): when the cache is down they
    # must not believe they hold it, nor be stopped for ever. ``False`` = "already there".
    @_fail_open("add", lambda *a, **k: False)
    def add(self, key, value, timeout=None, version=None):
        return super().add(key, value, timeout, version)

    @_fail_open("delete", lambda *a, **k: False)
    def delete(self, key, version=None):
        return super().delete(key, version)

    @_fail_open("delete_many", lambda *a, **k: None)
    def delete_many(self, keys, version=None):
        return super().delete_many(keys, version)

    @_fail_open("has_key", lambda *a, **k: False)
    def has_key(self, key, version=None):
        return super().has_key(key, version)

    @_fail_open("touch", lambda *a, **k: False)
    def touch(self, key, timeout=None, version=None):
        return super().touch(key, timeout, version)

    @_fail_open("clear", lambda *a, **k: None)
    def clear(self):
        return super().clear()

    # No fallback for the counters: a counter that cannot count must say so (ValueError, which
    # the callers of ``incr`` handle as "no such key").
    def incr(self, key, delta=1, version=None):
        if _paused():
            raise ValueError(f"Key '{key}' not found")
        try:
            return super().incr(key, delta, version)
        except (RedisError, OSError) as exc:
            _failed("incr", exc)
            raise ValueError(f"Key '{key}' not found") from exc
