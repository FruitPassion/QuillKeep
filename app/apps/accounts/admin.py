from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin, StackedInline
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from accounts.models import AllowedDiscordUser, Invitation, Profile, Role
from accounts.roles import role_of
from setup.modules import hidden_permissions, invitations_enabled


class HasUserFilter(admin.SimpleListFilter):
    title = _("Linked to a user")
    parameter_name = "has_user"

    def lookups(self, request, model_admin):
        return (("yes", _("Yes")), ("no", _("No")))

    def queryset(self, request, queryset):
        val = self.value()
        if val == "yes":
            return queryset.filter(user__isnull=False)
        if val == "no":
            return queryset.filter(user__isnull=True)
        return queryset


@admin.register(AllowedDiscordUser)
class AllowedDiscordUserAdmin(ModelAdmin):
    list_display = ("discord_id", "user_link", "note")
    search_fields = (
        "discord_id",
        "note",
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
    )
    list_filter = (HasUserFilter,)
    autocomplete_fields = ("user",)
    list_select_related = ("user",)
    ordering = ("discord_id",)
    actions = ("detach_user",)

    @admin.display(description=_("User"), ordering="user__username")
    def user_link(self, obj: AllowedDiscordUser):
        if not obj.user_id:
            return "-"
        url = reverse("admin:auth_user_change", args=[obj.user_id])
        return format_html('<a href="{}">{}</a>', url, obj.user.get_username())

    @admin.action(description=_("Detach user"))
    def detach_user(self, request, queryset):
        updated = queryset.update(user=None)
        self.message_user(request, f"{updated} {_('line(s) detached.')}")


class InvitationModeAdminMixin:
    """The invitations leave the admin (data kept) outside the "by invitation" mode."""

    def has_module_permission(self, request):
        return invitations_enabled(request) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return invitations_enabled(request) and super().has_view_permission(
            request, obj
        )

    def has_add_permission(self, request, *args):
        return invitations_enabled(request) and super().has_add_permission(
            request, *args
        )

    def has_change_permission(self, request, obj=None):
        return invitations_enabled(request) and super().has_change_permission(
            request, obj
        )

    def has_delete_permission(self, request, obj=None):
        return invitations_enabled(request) and super().has_delete_permission(
            request, obj
        )


@admin.register(Invitation)
class InvitationAdmin(InvitationModeAdminMixin, ModelAdmin):
    """Links for the "by invitation" registration mode (Instance settings > Registration)."""

    list_display = ("__str__", "state", "created_by", "expires_at", "used_by")
    list_filter = ("used_at",)
    search_fields = ("note",)
    readonly_fields = (
        "link",
        "created_by",
        "created_at",
        "used_by",
        "used_at",
    )

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("note", "expires_at")
        return (
            "link",
            "note",
            "expires_at",
            "created_by",
            "created_at",
            "used_by",
            "used_at",
        )

    @admin.display(description=_("State"))
    def state(self, obj):
        if obj.used_at:
            return _("Used")
        return _("Valid") if obj.is_valid else _("Expired")

    @admin.display(description=_("Link to send"))
    def link(self, obj):
        if not obj.pk:
            return "-"
        url = f"{settings.SITE_URL}{reverse('invitation_accept', args=[obj.token])}"
        return format_html(
            '<input type="text" readonly value="{}" onfocus="this.select()" '
            'class="border border-base-200 rounded-default px-3 py-2 w-full font-mono text-sm">',
            url,
        )

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def response_add(self, request, obj, post_url_continue=None):
        # Straight to the page that shows the link to send.
        self.message_user(request, _("Invitation created: copy its link below."))
        return HttpResponseRedirect(
            reverse("admin:accounts_invitation_change", args=[obj.pk])
        )


class ModulePermissionsMixin:
    """Leaves the permissions of turned-off modules out of the permission picker.

    The ones already granted are kept: the picker only submits what it shows, so they are put
    back after the form has saved the selection.
    """

    permissions_field: str

    def formfield_for_manytomany(self, db_field, request=None, **kwargs):
        field = super().formfield_for_manytomany(db_field, request=request, **kwargs)
        if field is not None and db_field.name == self.permissions_field:
            field.queryset = field.queryset.exclude(hidden_permissions(request))
        return field

    def save_related(self, request, form, formsets, change):
        granted = getattr(form.instance, self.permissions_field)
        hidden = list(granted.filter(hidden_permissions(request)))
        super().save_related(request, form, formsets, change)
        granted.add(*hidden)


class AllowedDiscordUserInline(StackedInline):
    model = AllowedDiscordUser
    extra = 0
    fk_name = "user"
    can_delete = True


class ProfileInline(StackedInline):
    model = Profile
    extra = 0
    max_num = 1
    can_delete = False


class RoleFilter(admin.SimpleListFilter):
    title = _("Role")
    parameter_name = "role"

    def lookups(self, request, model_admin):
        return Role.choices

    def queryset(self, request, queryset):
        value = self.value()
        if value == Role.GM:
            return queryset.filter(profile__role=Role.GM)
        if value == Role.PLAYER:  # no profile means a player
            return queryset.exclude(profile__role=Role.GM)
        return queryset


User = get_user_model()

for model in (User, Group):
    try:
        admin.site.unregister(model)
    except admin.sites.NotRegistered:
        pass


@admin.register(User)
class UserAdmin(ModulePermissionsMixin, DjangoUserAdmin, ModelAdmin):
    permissions_field = "user_permissions"
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    inlines = [ProfileInline, AllowedDiscordUserInline]
    list_display = (*DjangoUserAdmin.list_display, "role")
    list_filter = (*DjangoUserAdmin.list_filter, RoleFilter)
    list_select_related = ("profile",)

    @admin.display(description=_("Role"))
    def role(self, obj):
        return Role(role_of(obj)).label


@admin.register(Group)
class GroupAdmin(ModulePermissionsMixin, DjangoGroupAdmin, ModelAdmin):
    permissions_field = "permissions"
