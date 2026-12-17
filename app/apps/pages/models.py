from colorfield.fields import ColorField
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from mptt.models import MPTTModel, TreeForeignKey

from core.certainty import CERTAINTY_CHOICES, CERTAINTY_HINTS, CONFIRMED
from core.utils.convert import optimize_image
from core.visibility import (
    VIS_GROUPS,
    VIS_PRIVATE,
    VIS_PUBLIC,
    VIS_USERS,
    VISIBILITY_CHOICES,
)
from multilingual.query import TranslatableManager, TranslatableTreeManager
from pages import access, nav
from pages.managers import PageQuerySet
from pages.reserved import reserved_root_slugs


class Tag(models.Model):
    name = models.CharField(max_length=80, unique=True, verbose_name=_("Name"))
    slug = models.SlugField(max_length=100, unique=True, verbose_name=_("Slug"))
    description = models.TextField(
        blank=True, default="", verbose_name=_("Description")
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Tag")
        verbose_name_plural = _("Tags")
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class NavGroup(models.Model):
    """Navigation group (top level) to organize roots."""

    name = models.CharField(max_length=100, unique=True, verbose_name=_("Name"))
    order = models.PositiveSmallIntegerField(
        default=1, help_text=_("Display order (ascending)."), verbose_name=_("Order")
    )
    color = ColorField(
        blank=True,
        help_text=_("Optional, e.g., #3366cc or CSS name to style the title."),
        verbose_name=_("Color"),
    )

    visibility = models.CharField(
        max_length=10,
        choices=VISIBILITY_CHOICES,
        default=VIS_PUBLIC,
        verbose_name=_("Visibility"),
    )
    allowed_groups = models.ManyToManyField(
        Group,
        blank=True,
        related_name="navgroups_allowed",
        verbose_name=_("Allowed groups"),
    )
    allowed_users = models.ManyToManyField(
        User,
        blank=True,
        related_name="navgroups_allowed",
        verbose_name=_("Allowed users"),
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Navigation group")
        verbose_name_plural = _("Navigation groups")
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    def has_access(self, user) -> bool:
        if self.visibility == VIS_PUBLIC:
            return True
        if self.pk is None:
            return self._has_access_reference(user)
        # Looked up in what is computed once for the whole wiki (see pages.access).
        return self.pk in access.visible_navgroup_ids(user)

    def _has_access_reference(self, user) -> bool:
        """The rule itself, asked of the database: what ``access`` must agree with."""
        if self.visibility == VIS_PUBLIC:
            return True
        if not user.is_authenticated:
            return False
        if user.is_superuser or user.is_staff:
            return True
        if self.visibility == VIS_PRIVATE:
            return False
        if self.visibility == VIS_USERS:
            return self.allowed_users.filter(pk=user.pk).exists()
        if self.visibility == VIS_GROUPS:
            return self.allowed_groups.filter(user=user).exists()
        return False


class Page(MPTTModel):
    TYPE_GENERIC = "generic"
    TYPE_PERSON = "person"
    TYPE_PLACE = "place"
    TYPE_ITEM = "item"
    TYPE_ORG = "org"
    TYPE_EVENT = "event"
    TYPE_CREATURE = "creature"
    TYPE_FACTION = "faction"
    TYPE_POWER = "power"
    TYPE_TECH = "tech"

    TYPE_CHOICES = [
        (TYPE_GENERIC, ""),
        (TYPE_PERSON, _("Character")),
        (TYPE_PLACE, _("Place")),
        (TYPE_ITEM, _("Item")),
        (TYPE_ORG, _("Organization")),
        (TYPE_EVENT, _("Event")),
        (TYPE_CREATURE, _("Creature / Monster")),
        (TYPE_FACTION, _("Faction / Religion")),
        (TYPE_POWER, _("Power / Spell")),
        (TYPE_TECH, _("Technology / Artifact")),
    ]

    title = models.CharField(max_length=200, verbose_name=_("Title"))
    slug = models.SlugField(
        max_length=200,
        help_text=_("URL segment (e.g., 'kingdom-history')"),
        verbose_name=_("Slug"),
    )
    parent = TreeForeignKey(
        "self",
        null=True,
        blank=True,
        related_name="children",
        on_delete=models.CASCADE,
        verbose_name=_("Parent"),
    )
    content_md = models.TextField(
        blank=True, default="", verbose_name=_("Content (Markdown)")
    )
    is_published = models.BooleanField(default=True, verbose_name=_("Published"))
    show_in_nav = models.BooleanField(
        default=True, verbose_name=_("Show in navigation")
    )
    nav_group = models.ForeignKey(
        "NavGroup",
        null=True,
        blank=True,
        related_name="pages",
        on_delete=models.SET_NULL,
        help_text=_("Navigation group (inherited from roots)."),
        verbose_name=_("Navigation group"),
    )
    cover_image = models.ImageField(
        upload_to="covers/",
        blank=True,
        verbose_name=_("Cover image"),
        help_text=_("Shown at the top of the page and in link previews."),
    )
    icon = models.CharField(
        max_length=50,
        blank=True,
        help_text=_(
            "From the RPG-Awesome list (e.g., 'ra-dragon') or FontAwesome (e.g., 'fa-solid fa-dragon')"
        ),
        verbose_name=_("Icon"),
    )
    type = models.CharField(
        max_length=20, choices=TYPE_CHOICES, default=TYPE_PERSON, verbose_name=_("Type")
    )
    certainty = models.CharField(
        max_length=12,
        choices=CERTAINTY_CHOICES,
        default=CONFIRMED,
        blank=True,
        help_text=_(
            "How sure the wiki is of what the page says. Confirmed pages have no mark."
        ),
        verbose_name=_("Certainty"),
    )

    visibility = models.CharField(
        max_length=10,
        choices=VISIBILITY_CHOICES,
        default=VIS_PUBLIC,
        verbose_name=_("Visibility"),
    )
    allowed_groups = models.ManyToManyField(
        Group,
        blank=True,
        related_name="pages_allowed",
        verbose_name=_("Allowed groups"),
    )
    allowed_users = models.ManyToManyField(
        User, blank=True, related_name="pages_allowed", verbose_name=_("Allowed users")
    )

    edit_groups = models.ManyToManyField(
        Group, blank=True, related_name="editable_pages", verbose_name=_("Edit groups")
    )
    edit_users = models.ManyToManyField(
        User, blank=True, related_name="editable_pages", verbose_name=_("Edit users")
    )

    objects = PageQuerySet.as_manager()
    # The manager that django-mptt uses for get_children(), get_ancestors()...: translated like
    # ``objects`` (declared after it, so that ``objects`` stays the default manager).
    tree = TranslatableTreeManager()

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated at"))
    # What "recent pages" are sorted by (see pages.recent).
    published_at = models.DateTimeField(
        null=True,
        editable=False,
        db_index=True,
        verbose_name=_("First published at"),
    )
    text_changed_at = models.DateTimeField(
        null=True,
        editable=False,
        db_index=True,
        verbose_name=_("Text changed at"),
    )

    tags = models.ManyToManyField(
        "Tag", blank=True, related_name="pages", verbose_name=_("Tags")
    )

    class MPTTMeta:
        order_insertion_by = ["title"]

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Page")
        verbose_name_plural = _("Pages")
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "slug"], name="uniq_sibling_slug"
            ),
        ]
        indexes = [models.Index(fields=["parent", "slug"])]
        ordering = ["title"]

    def __str__(self):
        return f"{self.title} ({self.path})"

    @property
    def ancestors(self):
        return list(self.get_ancestors())

    @property
    def path_segments(self):
        return [p.slug for p in self.ancestors] + [self.slug]

    @property
    def path(self):
        return "/".join(self.path_segments)

    @property
    def certainty_hint(self) -> str:
        """A few words on what the certainty of the page means; empty for a confirmed page."""
        return str(CERTAINTY_HINTS.get(self.certainty, ""))

    def get_absolute_url(self):
        # From the structure of the wiki kept in memory (pages.nav): a list of fifty links
        # must not cost fifty queries for the ancestors of each page.
        if self.pk is not None and (path := nav.path_of(self.pk)) is not None:
            return nav.page_url(path)
        return "/" + self.path + "/"

    def clean(self):
        if not self.slug:
            self.slug = slugify(self.title)
        if self.parent_id is None and self.slug in reserved_root_slugs():
            raise ValidationError(
                {
                    "slug": _(
                        "This address is taken by the site itself: choose another one, "
                        "or put the page under another."
                    )
                }
            )
        # inherit nav_group from root
        if (
            self.parent_id
            and self.pk
            and self.nav_group_id != self.get_root().nav_group_id
        ):
            self.nav_group = self.get_root().nav_group

    def save(self, *args, **kwargs):
        optimize_image(self.cover_image, max_width=1600)
        # Kept for good: published again, a page is not a new one.
        if self.is_published and self.published_at is None:
            self.published_at = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "published_at"}
        super().save(*args, **kwargs)
        if self.parent_id is None:
            type(self).objects.filter(tree_id=self.tree_id).exclude(pk=self.pk).update(
                nav_group=self.nav_group
            )

    def _self_access(self, user) -> bool:
        if self.visibility == VIS_PUBLIC:
            return True
        if not user.is_authenticated:
            return False
        if user.is_superuser or user.is_staff:
            return True
        if self.visibility == VIS_PRIVATE:
            return False
        if self.visibility == VIS_USERS:
            return self.allowed_users.filter(pk=user.pk).exists()
        if self.visibility == VIS_GROUPS:
            return self.allowed_groups.filter(user=user).exists()
        return False

    def has_access(self, user) -> bool:
        if self.pk is None:  # not saved yet: nothing to look up
            return self._has_access_reference(user)
        # Looked up in what is computed once for the whole wiki (see pages.access).
        return self.pk in access.visible_page_ids(user)

    def _has_access_reference(self, user) -> bool:
        """The rule itself, asked of the database page by page: what ``access`` must agree with."""
        if self.can_edit(user):
            self_access_ok = True
        else:
            self_access_ok = self._self_access(user)

        if not self_access_ok:
            return False

        if self.nav_group and not self.nav_group.has_access(user):
            if not self.can_edit(user):
                return False

        for anc in self.get_ancestors():
            if not anc._self_access(user):
                return False
            if anc.nav_group and not anc.nav_group.has_access(user):
                return False
        return True

    def can_edit(self, user) -> bool:
        if not user.is_authenticated:
            return False
        if user.is_superuser or user.is_staff:
            return True
        if self.edit_users.filter(pk=user.pk).exists():
            return True
        if self.edit_groups.filter(user=user).exists():
            return True
        return False


class PageTemplate(models.Model):
    """A starting point for new pages: the text, type, icon and tags a new page begins with.

    Not a page: it has no place in the tree, nor in the search, the links or the recent pages.
    """

    name = models.CharField(max_length=100, unique=True, verbose_name=_("Name"))
    description = models.TextField(
        blank=True,
        default="",
        help_text=_("Says what the template is for, in the list of templates."),
        verbose_name=_("Description"),
    )
    content_md = models.TextField(
        blank=True, default="", verbose_name=_("Content (Markdown)")
    )
    type = models.CharField(
        max_length=20,
        choices=Page.TYPE_CHOICES,
        default=Page.TYPE_GENERIC,
        verbose_name=_("Type"),
    )
    icon = models.CharField(
        max_length=50,
        blank=True,
        help_text=_(
            "From the RPG-Awesome list (e.g., 'ra-dragon') or FontAwesome (e.g., 'fa-solid fa-dragon')"
        ),
        verbose_name=_("Icon"),
    )
    tags = models.ManyToManyField(
        Tag, blank=True, related_name="templates", verbose_name=_("Tags")
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Updated at"))

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Page template")
        verbose_name_plural = _("Page templates")
        ordering = ["name"]

    def __str__(self):
        return self.name


class PageRevision(models.Model):
    """The texts of a page as they were once saved (see pages.history)."""

    page = models.ForeignKey(
        Page,
        related_name="revisions",
        on_delete=models.CASCADE,
        verbose_name=_("Page"),
    )
    title = models.CharField(max_length=200, verbose_name=_("Title"))
    content_md = models.TextField(
        blank=True, default="", verbose_name=_("Content (Markdown)")
    )
    # {"fr": {"title": "...", "content_md": "..."}}, as in multilingual.Translation.
    translations = models.JSONField(
        blank=True, default=dict, verbose_name=_("Translations")
    )
    author = models.ForeignKey(
        User,
        null=True,
        blank=True,
        related_name="page_revisions",
        on_delete=models.SET_NULL,
        verbose_name=_("Author"),
    )
    restored_from = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        related_name="+",
        on_delete=models.SET_NULL,
        verbose_name=_("Restored from"),
    )
    # Not auto_now_add: the first version of an older page is dated from its last change.
    created_at = models.DateTimeField(
        default=timezone.now, verbose_name=_("Created at")
    )

    class Meta:
        verbose_name = _("Page version")
        verbose_name_plural = _("Page versions")
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["page", "created_at"])]

    def __str__(self):
        return f"{self.page_id} @ {self.created_at:%Y-%m-%d %H:%M}"


class Relation(models.Model):
    class Type(models.TextChoices):
        ALLY = "ally", _("Ally")
        ENEMY = "enemy", _("Enemy")
        MEMBER = "member", _("Member")
        BELONGS = "belongs", _("Belongs to")
        PARENT = "parent", _("Parent")
        CHILD = "child", _("Child")
        RELATED = "related", _("Related to")

    source = models.ForeignKey(
        Page,
        related_name="relations_out",
        on_delete=models.CASCADE,
        verbose_name=_("Source"),
    )
    target = models.ForeignKey(
        Page,
        related_name="relations_in",
        on_delete=models.CASCADE,
        verbose_name=_("Target"),
    )
    type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.RELATED,
        verbose_name=_("Type"),
    )
    description = models.TextField(
        blank=True, default="", verbose_name=_("Description")
    )

    objects = TranslatableManager()

    class Meta:
        base_manager_name = "objects"
        verbose_name = _("Relation")
        verbose_name_plural = _("Relations")
        indexes = [
            models.Index(fields=["source", "type"]),
            models.Index(fields=["target", "type"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(source=models.F("target")), name="no_self_relation"
            ),
        ]

    # A relation reads from its source: "<source> is a member of <target>", and, for the two
    # family types, "<source>, parent: <target>". Each page words it from its own side.
    @property
    def label_from_source(self) -> str:
        if self.type == self.Type.MEMBER:
            return _("Member of")
        return self.get_type_display()

    @property
    def label_from_target(self) -> str:
        if self.type == self.Type.PARENT:
            return self.Type.CHILD.label
        if self.type == self.Type.CHILD:
            return self.Type.PARENT.label
        if self.type == self.Type.BELONGS:
            return _("Includes")
        return self.get_type_display()

    def __str__(self):
        return f"{self.get_type_display()} : {self.source} → {self.target}"


class PageSlugAlias(models.Model):
    page = models.ForeignKey(
        Page,
        related_name="slug_aliases",
        on_delete=models.CASCADE,
        verbose_name=_("Page"),
    )
    slug = models.SlugField(max_length=200, unique=True, verbose_name=_("Slug"))

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        verbose_name = _("Page slug alias")
        verbose_name_plural = _("Page slug aliases")
        ordering = ["slug"]

    def __str__(self):
        return f"{self.slug} -> {self.page_id}"


class PageFlag(models.Model):
    """A personal mark on a page: a favourite, or something to read later. Only its owner sees it."""

    FAVOURITE = "favourite"
    LATER = "later"
    KIND_CHOICES = [
        (FAVOURITE, _("Favourite")),
        (LATER, _("Read later")),
    ]

    user = models.ForeignKey(
        User,
        related_name="page_flags",
        on_delete=models.CASCADE,
        verbose_name=_("User"),
    )
    page = models.ForeignKey(
        Page,
        related_name="flags",
        on_delete=models.CASCADE,
        verbose_name=_("Page"),
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, verbose_name=_("Kind"))
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        verbose_name = _("Page flag")
        verbose_name_plural = _("Page flags")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "page", "kind"], name="unique_page_flag"
            )
        ]
        indexes = [models.Index(fields=["user", "kind"])]

    def __str__(self):
        return f"{self.user_id} {self.kind} {self.page_id}"


class PageLink(models.Model):
    from_page = models.ForeignKey(
        Page,
        related_name="outgoing_links",
        on_delete=models.CASCADE,
        verbose_name=_("From page"),
    )
    to_page = models.ForeignKey(
        Page,
        related_name="incoming_links",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        verbose_name=_("To page"),
    )
    target_slug = models.SlugField(max_length=200, verbose_name=_("Target slug"))
    label = models.CharField(max_length=200, verbose_name=_("Label"))
    target_title = models.CharField(
        max_length=200, blank=True, default="", verbose_name=_("Name written")
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        verbose_name = _("Page link")
        verbose_name_plural = _("Page links")
        indexes = [
            models.Index(fields=["from_page"]),
            models.Index(fields=["to_page"]),
            models.Index(fields=["target_slug"]),
        ]

    def __str__(self):
        return f"{self.from_page_id} -> {self.to_page_id or self.target_slug}"
