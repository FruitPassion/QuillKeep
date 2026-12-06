"""Live preview of the look of the site, for the *Instance settings* form of the admin.

The form shows an iframe of the real site; each time a setting changes, the browser asks
``preview_css`` what the site would look like with the values typed so far (nothing is saved) and
swaps them into the iframe. The colours come from the same code as the site (setup.theming),
so what the preview shows is what saving gives.
"""

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from pages.models import Page
from pages.views import page_detail

from . import theming
from .page_types import PAGE_TYPES
from .services import build_theme_inputs

SAMPLE = "sample"


def sample_types():
    """(key, label) of the types of page, for the sample page."""
    labels = dict(Page.TYPE_CHOICES)
    return [(key, labels.get(key, key)) for key in PAGE_TYPES]


@require_POST
def preview_css(request):
    """What the site would look like with the settings posted by the form (nothing is saved)."""
    overrides = getattr(settings, "INSTANCE_OVERRIDES", {})

    def pick(name):
        # What the environment forces stays forced: the form cannot change it.
        return str(overrides.get(name) or request.POST.get(name, "")).strip()

    type_colors = {
        key: request.POST.get(f"type_color_{key}", "").strip() for key in PAGE_TYPES
    }
    inputs = build_theme_inputs(pick, type_colors)
    return JsonResponse(
        {
            "css": theming.theme_css(inputs),
            "attrs": inputs.attributes(
                background=request.POST.get("has_background") == "1"
            ),
            "issues": theming.contrast_issues(inputs),
            "colors": theming.effective_colors(inputs),
        }
    )


@require_GET
def preview_page(request):
    """A page of the site, as the iframe of the preview shows it.

    ``?target=sample`` (default): a page with every component the look touches. Otherwise the id
    of a published page of the wiki, rendered as the public site renders it (anything else: the sample).
    """
    request.theme_preview = True  # templates/partials/hero.html always draws the banner
    target = request.GET.get("target", SAMPLE)
    page = (
        Page.objects.filter(pk=target, is_published=True).first()
        if target.isdigit()
        else None
    )
    if (
        page is None
    ):  # the sample, also for a page that is gone: no 404 inside the preview
        return render(request, "setup/preview_page.html", {"types": sample_types()})
    return page_detail(request, path=page.path)


def preview_targets():
    """(value, label) choices of the preview selector: the sample, then a few real pages."""
    from django.utils.translation import gettext as _

    home = Page.objects.filter(
        slug="home", parent__isnull=True, is_published=True
    ).first()
    others = Page.objects.filter(is_published=True).exclude(
        pk=getattr(home, "pk", None)
    )
    targets = [(SAMPLE, _("Sample page"))]
    if home:
        targets.append((str(home.pk), _("Home page")))
    targets += [
        (str(page.pk), page.title) for page in others.order_by("tree_id", "lft")[:15]
    ]
    return targets
