"""Sign-up by invitation: the link stores its token in the session, the sign-up claims it."""

from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from accounts.models import Invitation
from setup.modules import invitations_enabled

SESSION_KEY = "invitation_token"


def has_valid_invitation(request) -> bool:
    token = request.session.get(SESSION_KEY)
    return bool(token) and Invitation.objects.valid().filter(token=token).exists()


def claim_invitation(request):
    """Uses up the invitation of this session; None if it is gone or someone else got it."""
    token = request.session.pop(SESSION_KEY, None)
    return token if token and Invitation.claim(token) else None


def record_invitation_user(token, user):
    Invitation.objects.filter(token=token).update(used_by=user)


def invalid_invitation_response(request):
    # Not 404: LocaleMiddleware would answer it with a redirect to the wiki page of that path.
    return render(request, "account/invitation_invalid.html", status=410)


@require_GET
def accept_invitation(request, token):
    """The link sent to the invited person."""
    if (
        not invitations_enabled(request)
        or not Invitation.objects.valid().filter(token=token).exists()
    ):
        return invalid_invitation_response(request)
    request.session[SESSION_KEY] = token
    return redirect("account_signup")
