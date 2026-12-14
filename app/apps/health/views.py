from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import TemplateView
from unfold.views import UnfoldModelAdminViewMixin

from campaigns.models import Session
from health import mentions
from health.models import IgnoredTitle
from health.orphans import orphan_pages as find_orphan_pages
from health.wanted import create_url
from health.wanted import wanted_pages as find_wanted_pages
from pages import nav
from pages.models import Page
from setup.modules import HEALTH, module_required
from setup.services import get_instance_settings


def _admin_url(user, source) -> str | None:
    """The form of the text in the administration, if the user may open it."""
    opts = source.model._meta
    if not any(
        user.has_perm(f"{opts.app_label}.{action}_{opts.model_name}")
        for action in ("view", "change")
    ):
        return None
    return reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[source.pk])


class WantedPagesView(UnfoldModelAdminViewMixin, TemplateView):
    title = _("Wanted pages")
    permission_required = ("pages.change_page",)
    template_name = "admin/health/wanted_pages.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        may_add = user.has_perm("pages.add_page")
        context["rows"] = [
            {
                "title": wanted.title,
                "slug": wanted.slug,
                "create_url": create_url(wanted.title, wanted.slug, wanted.parent)
                if may_add
                else None,
                "sources": [
                    {
                        "kind": source.model._meta.verbose_name,
                        "name": source.name,
                        "url": _admin_url(user, source),
                    }
                    for source in wanted.sources.values()
                ],
            }
            for wanted in find_wanted_pages(get_instance_settings(self.request))
        ]
        # Without these, the header names this screen and not the list of the pages.
        context["content_title"] = self.title
        context["model_admin"] = None
        return context


@module_required(HEALTH)
def wanted_pages(request):
    view = WantedPagesView.as_view(model_admin=admin.site.get_model_admin(Page))
    return view(request)


class OrphanPagesView(UnfoldModelAdminViewMixin, TemplateView):
    title = _("Orphan pages")
    permission_required = ("pages.change_page",)
    template_name = "admin/health/orphan_pages.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rows"] = [
            {
                "page": page,
                "path": nav.path_of(page.pk),
                "change_url": reverse("admin:pages_page_change", args=[page.pk]),
            }
            for page in find_orphan_pages(get_instance_settings(self.request))
        ]
        # As for the wanted pages: the header names this screen.
        context["content_title"] = self.title
        context["model_admin"] = None
        return context


@module_required(HEALTH)
def orphan_pages(request):
    view = OrphanPagesView.as_view(model_admin=admin.site.get_model_admin(Page))
    return view(request)


# ------------------------------------------------------------------ unlinked mentions
#
# What the panel of the editor asks (frontend/admin/unlinked-mentions.js).

_KINDS = {"page": Page, "session": Session}


def _may_edit(request, model) -> bool:
    """Whether the user writes these texts (never, while their module is off)."""
    model_admin = admin.site.get_model_admin(model)
    return model_admin.has_change_permission(request) or (
        model_admin.has_add_permission(request)
    )


def _id(value: str) -> int | None:
    return int(value) if value.isdecimal() else None


def _change_url(obj) -> str:
    opts = obj._meta
    url = reverse(f"admin:{opts.app_label}_{opts.model_name}_change", args=[obj.pk])
    return f"{url}#unlinked-mentions"


@require_POST
@module_required(HEALTH)
def unlinked_mentions(request):
    """The mentions of the text being typed, by the page they name."""
    kind = request.POST.get("kind", "")
    model = _KINDS.get(kind)
    if model is None:
        raise Http404
    if not _may_edit(request, model):
        raise PermissionDenied
    source = _id(request.POST.get("id", "")) if model is Page else None
    text = request.POST.get("text", "").replace("\r\n", "\n")

    found: dict[int, list] = {}
    for mention in mentions.unlinked_mentions(text, source):
        found.setdefault(mention.page_id, []).append(
            {
                "line": mention.line,
                "ch": mention.ch,
                "length": mention.length,
                "written": mention.written,
                "replacement": mention.replacement,
                "before": mention.before,
                "after": mention.after,
            }
        )
    titles = dict(Page.objects.filter(pk__in=found).values_list("pk", "title"))
    return JsonResponse(
        {
            "pages": [
                {
                    "id": pk,
                    "title": titles[pk],
                    "path": nav.path_of(pk),
                    "mentions": rows,
                }
                for pk, rows in found.items()
                if pk in titles
            ]
        }
    )


@require_POST
@module_required(HEALTH)
def ignore_title(request):
    if not request.user.has_perm("pages.change_page"):
        raise PermissionDenied
    pk = _id(request.POST.get("page", ""))
    if pk is None:
        raise Http404
    IgnoredTitle.objects.get_or_create(page=get_object_or_404(Page, pk=pk))
    return JsonResponse({"ignored": pk})


@require_GET
@module_required(HEALTH)
def citing_texts(request, pk: int):
    """The pages and sessions that name a page without linking to it."""
    if not request.user.has_perm("pages.change_page"):
        raise PermissionDenied
    page = get_object_or_404(Page, pk=pk)
    sessions = Session.objects.all() if _may_edit(request, Session) else None
    pages, found_sessions = mentions.citing(page, sessions)
    return JsonResponse(
        {
            "results": [
                {
                    "kind": str(obj._meta.verbose_name),
                    "name": obj.title if isinstance(obj, Page) else str(obj),
                    "url": _change_url(obj),
                }
                for obj in [*pages, *found_sessions]
            ]
        }
    )
