import json

from django.contrib import admin, messages
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import models, transaction
from django.db.models import F, Window
from django.db.models.functions import Lag, Length
from django.http import Http404, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.http import urlencode
from django.utils.timezone import template_localtime
from django.utils.translation import gettext, ngettext
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView
from mptt.exceptions import InvalidMove
from mptt.forms import MPTTAdminForm
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action, display
from unfold.views import UnfoldModelAdminViewMixin
from unfold.widgets import UnfoldAdminTextareaWidget

from announcements.mixins import AnnounceAdminMixin
from core.admin import LoggedModelAdmin, MarkdownAdminMixin
from core.widgets import IconPreviewWidget
from multilingual.admin import (
    TranslationAdminMixin,
    TranslationInlineMixin,
    field_name,
    languages_for,
)
from multilingual.services import store, texts_of
from notifications.utils import log_change as notify_change
from pages import history
from pages.models import NavGroup, Page, PageRevision, PageTemplate, Relation, Tag
from pages.reserved import reserved_root_slugs


def annotate_paths(pages, ancestors=()):
    """
    Set `public_path` (e.g. "/kingdom/history/") on pages given in tree order (tree_id, lft),
    without one query per page like `Page.get_absolute_url` would do.
    `ancestors` are the ancestors of the first page when the list is only a subtree.
    """
    slugs = {a.level: a.slug for a in ancestors}
    for page in pages:
        slugs[page.level] = page.slug
        page.public_path = (
            "/" + "/".join(slugs[lvl] for lvl in range(page.level + 1)) + "/"
        )
    return pages


@admin.register(NavGroup)
class NavGroupAdmin(TranslationAdminMixin, ModelAdmin):
    list_display = ("name", "order", "visibility")
    list_filter = ("visibility",)
    search_fields = ("name",)
    filter_horizontal = ("allowed_groups", "allowed_users")
    fieldsets = (
        (None, {"fields": ("name", "order", "color")}),
        (
            _("Visibility"),
            {"fields": ("visibility", "allowed_groups", "allowed_users")},
        ),
    )


class PageAdminForm(MPTTAdminForm):
    """MPTTAdminForm refuses a parent that is the page itself or one of its descendants."""

    class Meta:
        model = Page
        fields = "__all__"  # noqa: S6559


class PageTreeView(UnfoldModelAdminViewMixin, TemplateView):
    """Tree of all pages with drag and drop (see frontend/admin/page-tree.js)."""

    title = _("Pages")
    permission_required = ("pages.change_page",)
    template_name = "admin/pages/page_tree.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pages = Page.objects.select_related("nav_group").order_by("tree_id", "lft")
        context["pages"] = annotate_paths(list(pages))
        context["move_url"] = reverse("admin:pages_page_tree_move")
        context["list_url"] = reverse("admin:pages_page_changelist")
        context["add_url"] = reverse("admin:pages_page_add")
        context["opts"] = Page._meta
        return context


REVISIONS_PER_PAGE = 50


def free_template_name(title):
    """The title, or else "title (2)", "title (3)"... : template names are unique."""
    limit = PageTemplate._meta.get_field("name").max_length
    base = title[:limit]
    name, number = base, 1
    while PageTemplate.objects.filter(name=name).exists():
        number += 1
        suffix = f" ({number})"
        name = base[: limit - len(suffix)] + suffix
    return name


class RelationOutInline(TranslationInlineMixin, TabularInline):
    """Relations going out of the page (the ones listed in "Relations" on the public page)."""

    model = Relation
    fk_name = "source"
    fields = ("type", "target", "description")
    autocomplete_fields = ("target",)
    extra = 0
    tab = True
    formfield_overrides = {
        models.TextField: {"widget": UnfoldAdminTextareaWidget(attrs={"rows": 2})}
    }
    verbose_name = _("Relation")
    verbose_name_plural = _("Relations")


@admin.register(Page)
class PageAdmin(
    AnnounceAdminMixin, TranslationAdminMixin, MarkdownAdminMixin, LoggedModelAdmin
):
    translation_fieldset_classes = ("tab",)
    unlinked_mentions = "page"
    form = PageAdminForm
    actions_list = ["open_tree"]
    actions_detail = ["make_template_from_page"]
    actions = ["make_template"]
    inlines = [RelationOutInline]
    change_form_before_template = "admin/pages/page/template_picker.html"

    list_display = (
        "indented_title",
        "type",
        "slug",
        "is_published",
        "nav_group",
        "visibility",
        "updated_at",
    )
    list_display_links = ("indented_title",)
    list_filter = (
        "type",
        "certainty",
        "is_published",
        "nav_group",
        "visibility",
        "tags",
    )
    list_per_page = 500
    ordering = ("tree_id", "lft")
    search_fields = ("title", "slug", "content_md")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = (
        "allowed_groups",
        "allowed_users",
        "edit_groups",
        "edit_users",
        "tags",
    )

    fieldsets = (
        (
            _("Details"),
            {
                "fields": (
                    "title",
                    "slug",
                    "nav_group",
                    "parent",
                    "type",
                    "certainty",
                    "icon",
                    "cover_image",
                    "is_published",
                    "show_in_nav",
                    "tags",
                ),
                "classes": ["tab"],
            },
        ),
        (_("Content (Markdown)"), {"fields": ("content_md",), "classes": ["tab"]}),
        (
            _("Visibility"),
            {
                "fields": (
                    "visibility",
                    "allowed_groups",
                    "allowed_users",
                    "edit_groups",
                    "edit_users",
                ),
                "classes": ["tab"],
            },
        ),
        (_("Info"), {"fields": ("created_at", "updated_at"), "classes": ["tab"]}),
    )
    readonly_fields = ("created_at", "updated_at")

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "icon":
            kwargs["widget"] = IconPreviewWidget
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj and obj.parent_id:
            ro.append("nav_group")
        return ro

    @display(description=_("Title"), ordering="lft")
    def indented_title(self, obj):
        return format_html(
            '<span style="padding-left:{}rem">{}</span>', obj.level * 1.25, obj.title
        )

    # ------------------------------------------------------------------ templates

    @staticmethod
    def _requested_template(request):
        """The template named by ``?template=<id>`` (``None``: no such one, or none asked)."""
        value = request.GET.get("template", "")
        if not value.isdigit():
            return None
        return PageTemplate.objects.filter(pk=int(value)).first()

    def get_changeform_initial_data(self, request):
        """A new page starts from the template asked for; what the address says wins."""
        initial = super().get_changeform_initial_data(request)
        template = self._requested_template(request)
        if template is None:
            return initial
        filled = {
            "content_md": template.content_md,
            "type": template.type,
            "icon": template.icon,
            "tags": list(template.tags.values_list("pk", flat=True)),
        }
        for code, _name in languages_for(request, Page):
            text = texts_of(template, code).get("content_md", "")
            filled[field_name(code, "content_md")] = text
        for name, value in filled.items():
            initial.setdefault(name, value)
        return initial

    def add_view(self, request, form_url="", extra_context=None):
        templates = list(PageTemplate.objects.only("pk", "name", "description"))
        chosen = self._requested_template(request)
        extra_context = {
            **(extra_context or {}),
            "page_templates": templates,
            "selected_template": chosen.pk if chosen else None,
        }
        return super().add_view(request, form_url, extra_context)

    @admin.action(
        description=_("Make a template from the selected pages"),
        permissions=["add_template"],
    )
    def make_template(self, request, queryset):
        """Copies the text, type, icon and tags (and the translated texts) of each page."""
        made = []
        with transaction.atomic():  # all the templates, or none
            for page in queryset.prefetch_related("tags"):
                template = PageTemplate.objects.create(
                    name=free_template_name(page.title),
                    content_md=page.content_md,
                    type=page.type,
                    icon=page.icon,
                )
                template.tags.set(page.tags.all())
                for code, _name in languages_for(request, Page):
                    texts = texts_of(page, code)
                    store(
                        template,
                        code,
                        {
                            "name": texts.get("title", ""),
                            "content_md": texts.get("content_md", ""),
                        },
                    )
                LogEntry.objects.log_actions(
                    user_id=request.user.pk,
                    queryset=[template],
                    action_flag=ADDITION,
                    change_message=gettext("Made from the page « %(title)s ».")
                    % {"title": page.title},
                    single_object=True,
                )
                made.append(template)
        if len(made) == 1:
            self.message_user(
                request,
                _("The template « %(name)s » was made: adjust it here.")
                % {"name": made[0].name},
            )
            return redirect("admin:pages_pagetemplate_change", made[0].pk)
        self.message_user(
            request,
            ngettext(
                "%(count)d template was made.",
                "%(count)d templates were made.",
                len(made),
            )
            % {"count": len(made)},
        )
        return None

    # "add_template", not "pages.add_pagetemplate": Unfold checks a permission written with its app
    # against the database, and warns while the tables are not there (the deployment check of the CI).
    @action(
        description=_("Make a template"),
        icon="content_copy",
        permissions=["add_template"],
    )
    def make_template_from_page(self, request, object_id):
        """The button of the page: opens the form of a new template filled in from this page,
        to name and adjust before saving (nothing is created by this click)."""
        if not Page.objects.filter(pk=object_id).exists():
            raise Http404
        return redirect(
            f"{reverse('admin:pages_pagetemplate_add')}?{urlencode({'from_page': object_id})}"
        )

    def has_add_template_permission(self, request, obj=None):
        # ``obj``: Unfold asks it of the action of a page with the id of that page.
        return request.user.has_perm("pages.add_pagetemplate")

    # ------------------------------------------------------------------ history

    def save_model(self, request, obj, form, change):
        if change:
            history.keep_current(obj.pk)  # before the database is overwritten
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Here and not in save_model: the translations are stored just above.
        history.record(form.instance.pk, author=request.user)

    def history_view(self, request, object_id, extra_context=None):
        """The saved versions, above Django's list of actions (same permission checks)."""
        response = super().history_view(request, object_id, extra_context)
        if not isinstance(response, TemplateResponse):
            return response  # no such page
        page = response.context_data["object"]
        oldest_first = {"order_by": [F("created_at").asc(), F("id").asc()]}
        revisions = (
            PageRevision.objects.filter(page=page)
            .select_related("author", "restored_from")
            .defer("content_md", "translations")
            .annotate(
                size=Length("content_md"),
                previous_size=Window(Lag(Length("content_md")), **oldest_first),
                previous_id=Window(Lag("id"), **oldest_first),
            )
        )
        rows = Paginator(revisions, REVISIONS_PER_PAGE).get_page(request.GET.get("rp"))
        for revision in rows:
            if revision.previous_size is not None:
                revision.size_change = revision.size - revision.previous_size
        latest = PageRevision.objects.filter(page=page).first()
        response.context_data.update(
            revisions=rows,
            latest_is_current=latest is not None
            and history.same(history.state_of(latest), history.current_state(page.pk)),
            latest_id=latest.pk if latest else None,
            can_restore=self.has_change_permission(request, page),
        )
        return response

    def _history_context(self, request, page, **extra):
        return {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "original": page,
            **extra,
        }

    def _missing_version(self, request, page):
        # Never a 404 here: LocaleMiddleware turns a 404 on an unprefixed URL into a redirect.
        self.message_user(
            request, _("This version does not exist."), level=messages.ERROR
        )
        if page is None:
            return redirect("admin:pages_page_changelist")
        return redirect("admin:pages_page_history", page.pk)

    @staticmethod
    def _revision(page, value):
        if not str(value).isdigit():
            return None
        return PageRevision.objects.filter(page=page, pk=value).first()

    @staticmethod
    def _version_label(revision):
        date = date_format(template_localtime(revision.created_at), "DATETIME_FORMAT")
        author = revision.author.get_username() if revision.author else ""
        return f"{date} · {author}" if author else date

    def history_compare_view(self, request, pk):
        page = Page.objects.filter(pk=pk).first()
        if page is None:
            return self._missing_version(request, None)
        if not self.has_view_or_change_permission(request, page):
            raise PermissionDenied
        old = self._revision(page, request.GET.get("from"))
        to = request.GET.get("to", "current")
        new = None if to == "current" else self._revision(page, to)
        if old is None or (to != "current" and new is None):
            return self._missing_version(request, page)
        # Always read from the older to the newer, whatever was ticked.
        if new and (new.created_at, new.pk) < (old.created_at, old.pk):
            old, new = new, old
        after = history.state_of(new) if new else history.current_state(page.pk)
        context = self._history_context(
            request,
            page,
            title=gettext("Compare two versions of %(page)s") % {"page": page.title},
            old_label=self._version_label(old),
            new_label=self._version_label(new) if new else gettext("Current text"),
            changes=history.compare(history.state_of(old), after),
        )
        return TemplateResponse(
            request, "admin/pages/page_history_compare.html", context
        )

    def history_restore_view(self, request, pk, revision_pk):
        """GET shows what would change; only the POST of that screen restores."""
        page = Page.objects.filter(pk=pk).first()
        if page is None:
            return self._missing_version(request, None)
        if not self.has_change_permission(request, page):
            raise PermissionDenied
        revision = self._revision(page, revision_pk)
        if revision is None:
            return self._missing_version(request, page)
        label = self._version_label(revision)

        if request.method == "POST":
            with transaction.atomic():
                restored = history.restore(revision, request.user)
                if restored:
                    page.refresh_from_db()
                    self.log_change(
                        request,
                        page,
                        gettext("Restored the version of %(date)s.") % {"date": label},
                    )
                    notify_change(
                        request.user,
                        page,
                        "update",
                        f"{request.user} has restored Page « {page.title} »",
                    )
            if restored:
                self.message_user(
                    request,
                    gettext("Restored the version of %(date)s.") % {"date": label},
                    level=messages.SUCCESS,
                )
            return redirect("admin:pages_page_history", page.pk)

        context = self._history_context(
            request,
            page,
            title=gettext("Restore a version of %(page)s") % {"page": page.title},
            old_label=gettext("Current text"),
            new_label=label,
            changes=history.compare(
                history.current_state(page.pk), history.state_of(revision)
            ),
            restore=True,
        )
        return TemplateResponse(
            request, "admin/pages/page_history_compare.html", context
        )

    # ------------------------------------------------------------------ tree view

    @action(description=_("Page tree"), icon="account_tree")
    def open_tree(self, request):
        return redirect(reverse("admin:pages_page_tree"))

    def get_urls(self):
        custom = [
            path(
                "tree/",
                self.admin_site.admin_view(PageTreeView.as_view(model_admin=self)),
                name="pages_page_tree",
            ),
            path(
                "tree/move/",
                self.admin_site.admin_view(self.tree_move_view),
                name="pages_page_tree_move",
            ),
            path(
                "<int:pk>/history/compare/",
                self.admin_site.admin_view(self.history_compare_view),
                name="pages_page_history_compare",
            ),
            path(
                "<int:pk>/history/<int:revision_pk>/restore/",
                self.admin_site.admin_view(self.history_restore_view),
                name="pages_page_history_restore",
            ),
        ]
        return custom + super().get_urls()

    @staticmethod
    def _error(message, status=400):
        # Never a 404 here: LocaleMiddleware turns a 404 on an unprefixed URL into a redirect.
        return JsonResponse({"ok": False, "error": str(message)}, status=status)

    def tree_move_view(self, request):
        """
        Move a page: POST {"node": id, "parent": id|null, "previous": id|null}, "previous" being the
        sibling after which the page is placed (null: first child of "parent", or first root).
        Goes through save() and the usual logs, unlike django-mptt's own drag and drop.
        """
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self.has_change_permission(request):
            return self._error(_("Permission denied."), 403)
        try:
            payload = json.loads(request.body)
            node_id = int(payload["node"])
            parent_id = payload.get("parent")
            previous_id = payload.get("previous")
        except (ValueError, KeyError, TypeError):
            return self._error(_("Invalid request."))

        node = Page.objects.filter(pk=node_id).first()
        if node is None:
            return self._error(_("Page not found."))
        if not self.has_change_permission(request, node):
            return self._error(_("Permission denied."), 403)

        parent = Page.objects.filter(pk=parent_id).first() if parent_id else None
        previous = Page.objects.filter(pk=previous_id).first() if previous_id else None
        if (parent_id and parent is None) or (previous_id and previous is None):
            return self._error(_("Page not found."))
        if previous and previous.parent_id != (parent.pk if parent else None):
            return self._error(_("Invalid request."))

        if parent is None and node.slug in reserved_root_slugs():
            return self._error(
                _("This address is taken by the site itself: choose another one.")
            )
        if (
            Page.objects.filter(parent=parent, slug=node.slug)
            .exclude(pk=node.pk)
            .exists()
        ):
            return self._error(
                _("A page with the same slug already exists at this level.")
            )

        try:
            with transaction.atomic():
                self._move(node, parent, previous)
                node.refresh_from_db()
                root = node.get_root()
                if node.nav_group_id != root.nav_group_id:
                    # Same rule as Page.clean(): a page follows the navigation group of its root.
                    Page.objects.filter(
                        pk__in=node.get_descendants(include_self=True).values("pk")
                    ).update(nav_group=root.nav_group)
                    node.refresh_from_db()
                node.save()  # signals: wiki links, image usages
                LogEntry.objects.log_actions(
                    user_id=request.user.pk,
                    queryset=[node],
                    action_flag=CHANGE,
                    change_message=_("Moved in the page tree."),
                    single_object=True,
                )
                notify_change(
                    request.user,
                    node,
                    "update",
                    f"{request.user} has moved Page « {node.title} »",
                )
        except InvalidMove:
            return self._error(_("A page cannot be moved inside itself."))

        subtree = list(node.get_descendants(include_self=True))
        annotate_paths(subtree, ancestors=node.get_ancestors())
        return JsonResponse(
            {"ok": True, "paths": {p.pk: p.public_path for p in subtree}}
        )

    @staticmethod
    def _move(node, parent, previous):
        if previous:
            node.move_to(previous, "right")
        elif parent:
            node.move_to(parent, "first-child")
        else:
            first_root = (
                Page.objects.filter(parent__isnull=True)
                .exclude(pk=node.pk)
                .order_by("tree_id")
                .first()
            )
            if first_root:
                node.move_to(first_root, "left")


@admin.register(PageTemplate)
class PageTemplateAdmin(TranslationAdminMixin, MarkdownAdminMixin, ModelAdmin):
    list_display = ("name", "type", "updated_at")
    list_filter = ("type",)
    search_fields = ("name", "description", "content_md")
    filter_horizontal = ("tags",)
    fieldsets = (
        (None, {"fields": ("name", "description", "type", "icon", "tags")}),
        (_("Content (Markdown)"), {"fields": ("content_md",)}),
    )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "icon":
            kwargs["widget"] = IconPreviewWidget
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    def get_changeform_initial_data(self, request):
        """``?from_page=<id>`` (the button of a page): a new template starts as a copy of it."""
        initial = super().get_changeform_initial_data(request)
        value = request.GET.get("from_page", "")
        page = Page.objects.filter(pk=value).first() if value.isdigit() else None
        # Copying a page is reading it: not for an account that may not see pages.
        if page is None or not request.user.has_perm("pages.view_page"):
            return initial
        filled = {
            "name": free_template_name(page.title),
            "content_md": page.content_md,
            "type": page.type,
            "icon": page.icon,
            "tags": list(page.tags.values_list("pk", flat=True)),
        }
        for code, _name in languages_for(request, PageTemplate):
            texts = texts_of(page, code)
            filled[field_name(code, "name")] = texts.get("title", "")
            filled[field_name(code, "content_md")] = texts.get("content_md", "")
        for name, val in filled.items():
            initial.setdefault(name, val)
        return initial


@admin.register(Relation)
class RelationAdmin(TranslationAdminMixin, ModelAdmin):
    list_display = ("type", "source", "target")
    list_filter = ("type",)
    search_fields = ("source__title", "target__title", "description")
    autocomplete_fields = ("source", "target")


@admin.register(Tag)
class TagAdmin(TranslationAdminMixin, ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug", "description")
    prepopulated_fields = {"slug": ("name",)}
