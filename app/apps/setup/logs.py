"""Keeps the container health check out of the development server's request log."""

import logging


class HideHealthChecks(logging.Filter):
    """The check runs every 30 seconds: its lines would drown the real requests."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "/healthz" not in record.getMessage()


def install() -> None:
    # On the logger, not on a handler: Django configures its own handlers and loggers, after
    # the settings are read, and would drop a filter added earlier.
    logger = logging.getLogger("django.server")
    if not any(isinstance(f, HideHealthChecks) for f in logger.filters):
        logger.addFilter(HideHealthChecks())
