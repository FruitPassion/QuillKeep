from django.utils.translation import gettext_lazy as _

VIS_PUBLIC = "public"  # visible by everyone
VIS_GROUPS = "groups"  # visible to selected groups members + staff/superuser
VIS_USERS = "users"  # visible to selected users + staff/superuser
VIS_PRIVATE = "private"  # visible to staff/superuser only

VISIBILITY_CHOICES = [
    (VIS_PUBLIC, _("Public")),
    (VIS_GROUPS, _("Groups")),
    (VIS_USERS, _("Users")),
    (VIS_PRIVATE, _("Private (staff/superuser)")),
]
