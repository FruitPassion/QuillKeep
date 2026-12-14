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
from PIL import Image

from core.models import MarkdownImage
from core.utils.convert import convert_to_webp
from core.utils.markdown import render_markdown
from maps.models import Map
from pages import nav, wikilinks
from pages.models import Page
from pages.views import page_detail
from setup.modules import MAPS, MULTILINGUAL, is_enabled, module_required

MAX_IMAGE_BYTES = 20 * 1024 * 1024
IMAGE_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}


def _image_format(upload: UploadedFile) -> str | None:
    """The format of an uploaded image, or None if it is not a readable image of a known kind."""
    try:
        with Image.open(upload.file) as image:
            image.verify()
            image_format = image.format
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    finally:
        upload.file.seek(0)
    return image_format if image_format in IMAGE_FORMATS else None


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
    if upload.size > MAX_IMAGE_BYTES:
        return JsonResponse(
            {"error": _("This image is too large (20 MB at most).")}, status=400
        )
    # What the file claims to be (its name, its content type) proves nothing: look at the content.
    image_format = _image_format(upload)
    not_an_image = JsonResponse(
        {"error": _("This file is not a PNG, JPEG, WebP or GIF image.")}, status=400
    )
    if image_format is None:
        return not_an_image
    if image_format in ("PNG", "JPEG"):
        try:
            convert_to_webp(upload)
        except (OSError, ValueError, Image.DecompressionBombError):
            return not_an_image
    # A GIF keeps its animation and its format; the others are WebP.
    upload.name = MarkdownImage.filename("gif" if image_format == "GIF" else "webp")

    img = MarkdownImage.objects.create(
        file=upload,
        uploaded_by=request.user if request.user.is_authenticated else None,
    )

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
