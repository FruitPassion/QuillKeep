from urllib.parse import urlencode

from django.contrib import admin
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView
from unfold.views import UnfoldModelAdminViewMixin

from health.wanted import wanted_pages as find_wanted_pages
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


def _create_url(wanted) -> str:
    """The form of a new page, filled in with what the links say of it."""
    values = {"title": wanted.title[:200]}
    if wanted.slug:
        values["slug"] = wanted.slug[:200]
    if wanted.parent:
        values["parent"] = wanted.parent
    return f"{reverse('admin:pages_page_add')}?{urlencode(values)}"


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
                "create_url": _create_url(wanted) if may_add else None,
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
