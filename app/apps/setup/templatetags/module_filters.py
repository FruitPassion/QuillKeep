from django import template

from setup.modules import hidden_apps, invitations_enabled

register = template.Library()


@register.filter
def of_enabled_modules(entries, request):
    """Admin log entries, without those about the models of a turned-off module."""
    hidden = set(hidden_apps(request))
    no_invitations = not invitations_enabled(request)

    def is_hidden(entry):
        kind = entry.content_type
        if kind is None:
            return False
        return kind.app_label in hidden or (
            no_invitations
            and (kind.app_label, kind.model) == ("accounts", "invitation")
        )

    return [entry for entry in entries if not is_hidden(entry)]
