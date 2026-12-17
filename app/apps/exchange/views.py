import re
import time
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib import admin
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView
from unfold.views import UnfoldModelAdminViewMixin

from exchange.forms import ImportForm
from exchange.markdown_import import plan_import, run_import
from exchange.sources import ImportProblem, Vault
from pages.models import Page
from setup.modules import EXCHANGE, module_required

# The archive of a preview, kept until it is confirmed (or for an hour).
KEEP_SECONDS = 3600
# What the gateway lets through (client_max_body_size in nginx.conf.template).
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
# About 15 ms a page and, for a PNG or a JPEG, a conversion to WebP: the gateway gives up on a
# request after 30 seconds, while the import goes on in the application. A larger one is made with
# the command, which has no time limit.
MAX_WEB_PAGES = 1000
MAX_WEB_IMAGES = 150
_TOKEN = re.compile(r"[0-9a-f]{32}")


def _folder() -> Path:
    folder = Path(settings.DATA_DIR) / "imports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _forget_old():
    for file in _folder().glob("*.zip"):
        if time.time() - file.stat().st_mtime > KEEP_SECONDS:
            file.unlink(missing_ok=True)


def _kept(user, token: str) -> Path:
    return _folder() / f"{user.pk}-{token}.zip"


def _too_large_message():
    return _(
        "This import has more than %(pages)d pages or %(images)d images: import it with the "
        "import_markdown command."
    ) % {"pages": MAX_WEB_PAGES, "images": MAX_WEB_IMAGES}


class ImportView(UnfoldModelAdminViewMixin, TemplateView):
    title = _("Import")
    permission_required = ("pages.add_page",)
    template_name = "admin/exchange/import.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["content_title"] = self.title
        context["model_admin"] = None
        context.setdefault("form", ImportForm())
        return context

    def post(self, request, *args, **kwargs):
        form = ImportForm(request.POST, request.FILES)
        context = self.get_context_data(form=form)
        if not form.is_valid():
            return self.render_to_response(context)
        try:
            vault, token = self._vault(request, form)
            options = {
                "parent": form.parent,
                "visibility": form.cleaned_data["visibility"],
                "on_conflict": form.cleaned_data["on_conflict"],
            }
            plan = plan_import(vault, **options)
            too_large = (
                plan.new_pages + plan.new_folders > MAX_WEB_PAGES
                or len(plan.images) > MAX_WEB_IMAGES
            )
            if request.POST.get("confirm") and form.cleaned_data["token"]:
                if too_large:
                    raise ImportProblem(_too_large_message())
                result = run_import(vault, plan, request.user)
                _kept(request.user, token).unlink(missing_ok=True)
                context["result"] = result
                context["page_tree"] = reverse("admin:pages_page_tree")
                context["first_url"] = (
                    result.first_page.get_absolute_url() if result.first_page else None
                )
                return self.render_to_response(context)
        except ImportProblem as problem:
            form.add_error(None, str(problem))
            return self.render_to_response(context)
        # The preview: the same form comes back, with the token of the kept archive.
        form = ImportForm({**request.POST.dict(), "token": token})
        form.is_valid()
        context.update(form=form, plan=plan, too_large=too_large)
        if too_large:
            context["too_large_message"] = _too_large_message()
        return self.render_to_response(context)

    @staticmethod
    def _vault(request, form) -> tuple[Vault, str]:
        """The archive that was just sent, or the one kept for the preview."""
        _forget_old()
        token = form.cleaned_data["token"]
        if upload := form.cleaned_data["archive"]:
            if upload.size > MAX_ARCHIVE_BYTES:
                raise ImportProblem(_("This archive is too large."))
            vault = Vault.from_zip(upload)  # refused here if it is not a ZIP
            token = uuid4().hex
            # One archive at a time for each account: the earlier previews are of no use now.
            for earlier in _folder().glob(f"{request.user.pk}-*.zip"):
                earlier.unlink(missing_ok=True)
            with _kept(request.user, token).open("wb") as kept:
                for chunk in upload.chunks():
                    kept.write(chunk)
            return vault, token
        if not _TOKEN.fullmatch(token) or not _kept(request.user, token).exists():
            raise ImportProblem(_("The archive is no longer there: send it again."))
        return Vault.from_zip(_kept(request.user, token)), token


@module_required(EXCHANGE)
def import_pages(request):
    view = ImportView.as_view(model_admin=admin.site.get_model_admin(Page))
    return view(request)
