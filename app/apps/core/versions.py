"""A version number kept in the shared cache, to empty a family of cached values at once.

Values are stored under a key that contains the version; bumping it makes every old key unreachable
(they expire by themselves). A cache that forgets the number just gets a new one.
"""

import time

from django.core.cache import cache
from django.db import transaction


class Version:
    def __init__(self, key: str):
        self.key = key

    def get(self) -> int:
        value = cache.get(self.key)
        if value is None:
            value = time.time_ns()
            if not cache.add(self.key, value, None):
                value = cache.get(self.key) or value
        return value

    def bump(self, **kwargs) -> None:
        cache.set(self.key, time.time_ns(), None)
        # Once more at the commit: a worker that read the old data in between must not keep it
        # under the new version.
        transaction.on_commit(lambda: cache.set(self.key, time.time_ns(), None))


# What a rendered text depends on besides itself: which pages and maps exist, and where.
links = Version("links:version")

# What the connection graph is made of, besides the pages themselves: links, relations, tags,
# dates (see network.graph).
graph = Version("graph:version")

# Which sessions link to which page (see campaigns.links).
session_links = Version("campaigns:session-links")

# The titles whose mentions are not reported (see health.mentions).
ignored_titles = Version("health:ignored")
