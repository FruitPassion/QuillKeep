from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.files.uploadedfile import UploadedFile
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import translate_url
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_GET, require_POST

from core.utils.markdown import render_markdown
from core.utils.markdown_images import MAX_IMAGE_BYTES, ImageRejected, store_upload
from maps.models import Map
from pages import nav, wikilinks
from pages.models import Page
from pages.views import page_detail
from setup.modules import MAPS, MULTILINGUAL, is_enabled, module_required


@staff_member_required
@require_POST
def easymde_image_upload(request):
    """
    Endpoint for EasyMDE:
    - expects a file 'image' (default key on EasyMDE side)
    - saves the image
    - returns: {"data": {"filePath": "<url>"}}  (expected format)
    """
    upload: UploadedFile | None = request.FILES.get("image")
    if not upload:
        return JsonResponse(
            {"error": _("No file received (missing 'image' key).")}, status=400
        )
    try:
        img = store_upload(upload, request.user, max_bytes=MAX_IMAGE_BYTES)
    except ImageRejected as rejected:
        return JsonResponse({"error": str(rejected)}, status=400)

    return JsonResponse({"data": {"filePath": img.url}})


@staff_member_required
@require_POST
def easymde_preview(request):
    """
    Receive raw text in POST and return the HTML rendered with render_markdown.
    Used by the custom preview button in EasyMDE.
    """
    text = request.POST.get("text", "") or ""
    page = request.POST.get("page", "")  # the page being edited, if it is one
    source = int(page) if page.isdecimal() else None
    html = render_markdown(
        text, gm_notes=True, cache=False, source=source
    )  # typed again at each key
    return JsonResponse({"html": html})


@require_GET
def homepage(request):
    if not Page.objects.exists():
        return render(request, "empty_homepage.html")
    return page_detail(request, path="home")


@staff_member_required
@require_GET
def easymde_targets(request):
    """Maps and pages the Markdown editor can insert (`!map:<slug>`, `[[<link>]]`)."""
    maps = (
        list(Map.objects.order_by("title").values("id", "title", "slug"))
        if is_enabled(MAPS, request)
        else []
    )
    pages = [
        {
            "id": p.id,
            "title": p.title,
            "path": nav.path_of(p.id),
            "link": wikilinks.link_target(p.id),
        }
        for p in Page.objects.order_by("title").only("id", "title")
    ]
    return JsonResponse({"maps": maps, "pages": pages})


@require_GET
@module_required(MULTILINGUAL)
def switch_language(request, code):
    """Remember the language chosen in the menu and go back to the same page in that language.

    A link, not Django's ``set_language`` (a POST): a form needs a CSRF token, which makes every
    page different for each visitor and so impossible for a cache to share. Changing one's own
    display language is no action worth protecting.
    """
    if code not in dict(settings.LANGUAGES):
        raise Http404
    target = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        target = "/"
    # The address is read in the language of its own prefix, not in the one the cookie or the
    # browser gave this request: otherwise "/fr/page/" does not resolve when the active one is "en".
    with translation.override(
        translation.get_language_from_path(urlsplit(target).path)
        or translation.get_language()
    ):
        response = HttpResponseRedirect(translate_url(target, code))
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        code,
        max_age=settings.LANGUAGE_COOKIE_AGE,
        path=settings.LANGUAGE_COOKIE_PATH,
        domain=settings.LANGUAGE_COOKIE_DOMAIN,
        secure=settings.LANGUAGE_COOKIE_SECURE,
        httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
        samesite=settings.LANGUAGE_COOKIE_SAMESITE,
    )
    return response
