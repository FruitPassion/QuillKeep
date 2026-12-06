"""Who is what in the game (see accounts.models.Profile)."""

from accounts.models import Role

_CACHE_ATTR = "_can_see_gm_notes"


def role_of(user) -> str:
    profile = getattr(user, "profile", None)  # absent: the account has no row, a player
    return profile.role if profile else Role.PLAYER


def can_see_gm_notes(user) -> bool:
    """Game masters and superusers. A staff account is not enough: it may only be an editor."""
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    if not hasattr(user, _CACHE_ATTR):
        allowed = user.is_superuser or role_of(user) == Role.GM
        setattr(user, _CACHE_ATTR, allowed)
    return getattr(user, _CACHE_ATTR)
