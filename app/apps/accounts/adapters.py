from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.base.constants import AuthProcess
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _

from accounts.invitations import (
    claim_invitation,
    has_valid_invitation,
    invalid_invitation_response,
    record_invitation_user,
)
from accounts.models import AllowedDiscordUser
from setup.models import RegistrationMode
from setup.services import get_discord_credentials, get_instance_settings


def is_allowed_discord_uid(uid: str) -> bool:
    return AllowedDiscordUser.objects.filter(discord_id=str(uid)).exists()


def may_register(request) -> bool:
    """Open registration, or an invitation (see accounts.invitations) in invite mode."""
    mode = get_instance_settings(request).registration_mode
    if mode == RegistrationMode.OPEN:
        return True
    return mode == RegistrationMode.INVITE and has_valid_invitation(request)


class InstanceAccountAdapter(DefaultAccountAdapter):
    """Local sign-up follows the registration mode of the instance."""

    def is_open_for_signup(self, request):
        return may_register(request)

    def save_user(self, request, user, form, commit=True):
        # Claimed before the account exists: of two sign-ups with the same link, one is refused.
        token = None
        if get_instance_settings(request).registration_mode == RegistrationMode.INVITE:
            token = claim_invitation(request)
            if not token:
                raise ImmediateHttpResponse(invalid_invitation_response(request))
        user = super().save_user(request, user, form, commit)
        if token and user.pk:
            record_invitation_user(token, user)
        return user


class InstanceSocialAdapter(DefaultSocialAccountAdapter):
    """Discord is the only social provider. Its application comes from the instance settings.

    Registration closed: only the Discord accounts listed in ``AllowedDiscordUser`` may sign
    in. Registration open: any Discord account may. A listed account is also linked to its
    user on creation.
    """

    def list_apps(self, request, provider=None, client_id=None):
        apps = super().list_apps(request, provider=provider, client_id=client_id)
        credentials = get_discord_credentials()
        if credentials is None or provider not in (None, "discord"):
            return apps
        # The instance settings replace any Discord app declared elsewhere.
        from allauth.socialaccount.models import SocialApp

        apps = [app for app in apps if app.provider != "discord"]
        if client_id in (None, credentials[0]):
            apps.append(
                SocialApp(
                    provider="discord",
                    name="Discord",
                    client_id=credentials[0],
                    secret=credentials[1],
                )
            )
        return apps

    @staticmethod
    def _registration_is_open(request) -> bool:
        return may_register(request)

    def pre_social_login(self, request, sociallogin):
        if sociallogin.account.provider != "discord":
            raise PermissionDenied(_("Only Discord login allowed."))

        uid = str(sociallogin.account.uid)

        adu = AllowedDiscordUser.objects.filter(discord_id=uid).first()
        if not adu:
            if self._registration_is_open(request):
                return
            messages.error(
                request, _("Access restricted: your Discord account is not allowed.")
            )
            raise ImmediateHttpResponse(redirect("account_login"))

        if (
            request.user.is_authenticated
            and adu.user_id
            and adu.user_id != request.user.id
        ):
            messages.error(
                request,
                _("This Discord account is already associated with another user."),
            )
            raise ImmediateHttpResponse(redirect("account_login"))

        sa = SocialAccount.objects.filter(provider="discord", uid=uid).first()
        if sa and adu.user_id and sa.user_id != adu.user_id:
            # Incoherence between allowlist and existing SocialAccount link
            messages.error(
                request,
                _("This Discord account is already associated with another user."),
            )
            raise ImmediateHttpResponse(redirect("account_login"))

        # Listed with a user but never used (the setup screen, ADMIN_DISCORD_ID or the admin):
        # the first sign-in joins that user instead of starting a new sign-up.
        if (
            adu.user_id
            and not sa
            and not sociallogin.is_existing
            and sociallogin.state.get("process") != AuthProcess.CONNECT
        ):
            sociallogin.connect(request, adu.user)

    def is_open_for_signup(self, request, sociallogin):
        uid = str(sociallogin.account.uid)
        return self._registration_is_open(request) or is_allowed_discord_uid(uid)

    def save_user(self, request, sociallogin, form=None):
        uid = str(sociallogin.account.uid)
        invited = get_instance_settings(
            request
        ).registration_mode == RegistrationMode.INVITE and not is_allowed_discord_uid(
            uid
        )
        token = None
        if invited:
            token = claim_invitation(request)
            if not token:
                raise ImmediateHttpResponse(invalid_invitation_response(request))
        user = super().save_user(request, sociallogin, form)
        if token:
            record_invitation_user(token, user)
            # The invitation made this Discord account one of the allowed ones.
            AllowedDiscordUser.objects.get_or_create(
                discord_id=uid, defaults={"user": user}
            )
        AllowedDiscordUser.objects.filter(discord_id=uid, user__isnull=True).update(
            user=user
        )
        return user
