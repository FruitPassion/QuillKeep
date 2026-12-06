"""Gunicorn settings (read by ``entrypoint.sh``).

Environment variables:
  WEB_CONCURRENCY  worker processes (default: 2 x CPUs + 1, at most 8)
  WEB_THREADS      threads per worker (default: 4)

The application is I/O bound (SQLite, cache, templates), so threads let a worker serve several
requests while one waits; the processes use the cores. Memory is about 100 MB per worker.
"""

import os

# The CPUs this container may use (os.cpu_count() would say how many the machine has).
_cpus = len(os.sched_getaffinity(0))

bind = "0.0.0.0:8000"
worker_class = "gthread"
workers = int(os.environ.get("WEB_CONCURRENCY") or min(2 * _cpus + 1, 8))
threads = int(os.environ.get("WEB_THREADS") or 4)

# The application is loaded once, then forked: the workers share its memory (copy on write) and
# start at once. A restart of a worker after many requests keeps a leak from growing for ever.
preload_app = True
max_requests = 10000
max_requests_jitter = 1000

# The heartbeat file of the workers goes in memory: on a disk, a slow write could get a healthy
# worker killed.
worker_tmp_dir = "/dev/shm"

# nginx keeps its connections to the application open for 60 s; ours must outlive that, or a
# request sent just as gunicorn closes the connection would fail with a 502.
keepalive = 75
timeout = 30
graceful_timeout = 20

# No access log here: the gateway logs the requests, and the health checks would flood this one.
accesslog = None
errorlog = "-"


def when_ready(server):
    """Fill the memory of the application once, before the workers are forked from it: they all
    start with the map of the wiki and the settings of the instance, instead of each paying for
    them on its first request."""
    try:
        from django.conf import settings
        from django.db import connections
        from django.utils import translation

        from pages import nav
        from setup.services import get_instance_settings

        for language, _name in settings.LANGUAGES:
            with translation.override(language):
                get_instance_settings()
        nav.structure()
        connections.close_all()
    except Exception:  # never what stops the site from starting
        server.log.warning("Could not warm up the application", exc_info=True)


def pre_fork(server, worker):
    """No database connection opened while loading the application is inherited by a worker."""
    from django.db import connections

    connections.close_all()


def post_fork(server, worker):
    """The daily backup runs in a thread of each worker (see setup.backup): a thread does not
    survive the fork of the preloaded application, so it is started here."""
    from setup.backup import start_scheduler

    start_scheduler()
