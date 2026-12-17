"""The links of the sessions to the pages: recorded when written, shown on the page they name."""

from django.core.cache import cache
from django.db.models import Q

from campaigns.models import Campaign, Session, SessionLink
from core import versions
from core.visibility import VIS_GROUPS, VIS_PUBLIC, VIS_USERS
from pages.models import Page
from pages.utils import links_about, links_in


def rebuild_session_links(session: Session) -> None:
    SessionLink.objects.filter(session=session).delete()
    SessionLink.objects.bulk_create(
        SessionLink(
            session=session,
            to_page_id=pk,
            target_slug=slug[:200],
            target_title=title[:200],
        )
        for pk, slug, title, _label in links_in(session.content_md)
    )
    # A deleted session needs no new version: what is kept are ids, and it is no longer found.
    versions.session_links.bump()


def rebuild_session_links_about(page: Page) -> None:
    """``page`` has appeared, or changed its name or place."""
    sources = SessionLink.objects.filter(links_about(page)).values("session")
    for session in Session.objects.filter(pk__in=sources):
        rebuild_session_links(session)


def readable_campaigns(user):
    """The campaigns ``user`` may read: the rule of ``Campaign.has_access``, as one query."""
    if user.is_authenticated and (user.is_staff or user.is_superuser):
        return Campaign.objects.all()
    rule = Q(visibility=VIS_PUBLIC)
    if user.is_authenticated:
        rule |= Q(visibility=VIS_USERS, allowed_users=user)
        rule |= Q(visibility=VIS_GROUPS, allowed_groups__user=user)
    return Campaign.objects.filter(rule)


def sessions_mentioning(page: Page, user, exclude=()) -> list[Session]:
    """The sessions whose text links to ``page``, newest first, those ``user`` may read."""
    found = set(_sessions_linking_to(page.pk)) - {session.pk for session in exclude}
    if not found:  # most pages: no query
        return []
    return list(
        Session.objects.filter(pk__in=found, campaign__in=readable_campaigns(user))
        .select_related("campaign")
        .order_by("-date", "-id")
    )


def _sessions_linking_to(page_id: int) -> list[int]:
    """The ids of the sessions whose text links to the page, kept until a session is written."""
    key = f"session-links:{versions.session_links.get()}:{page_id}"
    found = cache.get(key)
    if found is None:
        found = list(
            SessionLink.objects.filter(to_page_id=page_id)
            .values_list("session_id", flat=True)
            .order_by()
            .distinct()
        )
        cache.set(key, found, 3600)
    return found
