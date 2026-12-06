"""Who may see which page, computed for the whole wiki at once.

Asking the database "may this visitor see this page?" for each page of a list (the navigation, the
children of a folder, the results of a search...) costs several queries per page. Here the answer
is computed once per visitor for *every* page, in a fixed number of queries and a single pass over
the tree, and kept in the shared cache. After that "may she see it?" is a lookup in a set.

The rules are those of ``Page.has_access`` (kept in ``pages.models`` as the reference, and
compared with this module by the tests):

- a page is readable if it is public, or if the visitor is named (user or group) on it, or if she
  may edit it; staff may read everything;
- the navigation group of the page must be readable too (except for who may edit the page);
- every ancestor must be readable on its own, with its own navigation group: the right to edit a
  page does not open its parents.

Invalidation: every change that can alter an answer bumps a version number (see
``pages.signals``); the cached sets carry the version in their key, so an old set is simply
never read again. A cache that loses the version gets a new one: the sets are computed again.
"""

import contextvars
import time

from django.core.cache import cache

from core.visibility import VIS_GROUPS, VIS_PUBLIC, VIS_USERS

VERSION_KEY = "access:version"
TTL = 3600

# One request keeps what it has already asked: a page of a hundred links must not go to the cache
# a hundred times. ``AccessMemoMiddleware`` opens it; outside a request there is no memory.
_memo: contextvars.ContextVar[dict | None] = contextvars.ContextVar(
    "access_memo", default=None
)
_last_version = 0


def version() -> int:
    """The current version of everything the cache holds about access and navigation."""
    memo = _memo.get()
    if memo is not None and "version" in memo:
        return memo["version"]
    value = cache.get(VERSION_KEY)
    if value is None:
        value = _new_version()
        # Two workers may both get here: the first one wins and the other follows.
        if not cache.add(VERSION_KEY, value, None):
            value = cache.get(VERSION_KEY) or value
    if memo is not None:
        memo["version"] = value
    return value


def _new_version() -> int:
    global _last_version
    _last_version = max(time.time_ns(), _last_version + 1)
    return _last_version


def bump() -> None:
    """Something that decides who sees what (or what the navigation shows) has changed."""
    cache.set(VERSION_KEY, _new_version(), None)
    memo = _memo.get()
    if memo is not None:
        memo.clear()


def profile(user) -> str:
    """What the answers depend on: nothing for visitors, "staff" for staff, the user otherwise."""
    if not getattr(user, "is_authenticated", False):
        return "anon"
    if user.is_superuser or user.is_staff:
        return "staff"
    return f"u{user.pk}"


class Visible:
    """The pages and the navigation groups one visitor may see."""

    __slots__ = ("pages", "navgroups")

    def __init__(self, pages: frozenset, navgroups: frozenset):
        self.pages = pages
        self.navgroups = navgroups


def visible(user) -> Visible:
    who = profile(user)
    memo = _memo.get()
    memo_key = ("visible", who)
    if memo is not None and memo_key in memo:
        return memo[memo_key]
    key = f"access:{version()}:{who}"
    found = cache.get(key)
    if found is None:
        found = _compute(user, who)
        cache.set(key, found, TTL)
    if memo is not None:
        memo[memo_key] = found
    return found


def visible_page_ids(user) -> frozenset:
    return visible(user).pages


def visible_navgroup_ids(user) -> frozenset:
    return visible(user).navgroups


def _compute(user, who: str) -> Visible:
    from pages.models import NavGroup, Page

    navgroups = list(NavGroup.objects.values_list("pk", "visibility"))
    pages = Page.objects.order_by("tree_id", "lft").values_list(
        "pk", "parent_id", "visibility", "nav_group_id"
    )

    if who == "staff":
        return Visible(
            frozenset(pk for pk, *_ in pages), frozenset(pk for pk, _vis in navgroups)
        )

    signed_in = who != "anon"
    nav_users = nav_groups = page_users = page_groups = editable = frozenset()
    if signed_in:
        group_ids = set(user.groups.values_list("pk", flat=True))
        nav_users = _pks(NavGroup.allowed_users.through, "navgroup_id", user_id=user.pk)
        page_users = _pks(Page.allowed_users.through, "page_id", user_id=user.pk)
        editable = _pks(Page.edit_users.through, "page_id", user_id=user.pk)
        if group_ids:
            nav_groups = _pks(
                NavGroup.allowed_groups.through, "navgroup_id", group_id__in=group_ids
            )
            page_groups = _pks(
                Page.allowed_groups.through, "page_id", group_id__in=group_ids
            )
            editable |= _pks(
                Page.edit_groups.through, "page_id", group_id__in=group_ids
            )

    def named(visibility, pk, users, groups) -> bool:
        if visibility == VIS_PUBLIC:
            return True
        if not signed_in:
            return False
        if visibility == VIS_USERS:
            return pk in users
        if visibility == VIS_GROUPS:
            return pk in groups
        return False  # private: staff only

    readable_navgroups = frozenset(
        pk for pk, vis in navgroups if named(vis, pk, nav_users, nav_groups)
    )

    seen = set()
    # Is the whole chain of ancestors of a page readable (each on its own, group included)?
    chain_ok = {None: True}
    for pk, parent_id, visibility, navgroup_id in pages:  # parents come before children
        own = named(visibility, pk, page_users, page_groups)
        group_ok = navgroup_id is None or navgroup_id in readable_navgroups
        parents_ok = chain_ok.get(parent_id, False)
        chain_ok[pk] = own and group_ok and parents_ok
        can_edit = pk in editable
        if parents_ok and (own or can_edit) and (group_ok or can_edit):
            seen.add(pk)
    return Visible(frozenset(seen), readable_navgroups)


def _pks(through, column: str, **where) -> frozenset:
    return frozenset(through.objects.filter(**where).values_list(column, flat=True))


class AccessMemoMiddleware:
    """Opens the per-request memory of this module (see ``_memo``)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _memo.set({})
        try:
            return self.get_response(request)
        finally:
            _memo.reset(token)
