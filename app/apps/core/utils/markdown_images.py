import re
from urllib.parse import urlparse

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext
from PIL import Image

from core.models import MarkdownImage
from core.utils.convert import convert_to_webp

MAX_IMAGE_BYTES = 20 * 1024 * 1024
IMAGE_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}

MD_IMAGE_RE = re.compile(r'!\[[^\]]*]\(([^)\s]+)(?:\s+"[^"]*")?\)')
HTML_IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)


def normalize_to_storage_name(url_or_path: str) -> str | None:
    if not url_or_path:
        return None

    u = url_or_path.strip()
    parsed = urlparse(u)
    path = parsed.path or u

    media_url = (settings.MEDIA_URL or "/media/").rstrip("/") + "/"
    if path.startswith(media_url):
        path = path[len(media_url) :]

    if not path.startswith("markdown_images/"):
        return None

    return path


def extract_storage_names(md: str) -> set[str]:
    if not md:
        return set()

    candidates = set()

    for m in MD_IMAGE_RE.findall(md):
        n = normalize_to_storage_name(m)
        if n:
            candidates.add(n)

    for m in HTML_IMG_RE.findall(md):
        n = normalize_to_storage_name(m)
        if n:
            candidates.add(n)

    return candidates


class ImageRejected(Exception):
    """The file is not an image the wiki accepts; the message says why, to whoever sent it."""


def image_format(upload: UploadedFile) -> str | None:
    """The format of an uploaded image, or None if it is not a readable image of a known kind."""
    try:
        with Image.open(upload.file) as image:
            image.verify()
            found = image.format
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    finally:
        upload.file.seek(0)
    return found if found in IMAGE_FORMATS else None


def store_upload(
    upload: UploadedFile, user=None, max_bytes: int = MAX_IMAGE_BYTES
) -> MarkdownImage:
    """Keeps an image that is to be shown in a text: PNG and JPEG become WebP, a GIF stays one.

    Raises ``ImageRejected`` for a file that is too large or is not an image.
    """
    if upload.size > max_bytes:
        raise ImageRejected(gettext("This image is too large (20 MB at most)."))
    not_an_image = ImageRejected(
        gettext("This file is not a PNG, JPEG, WebP or GIF image.")
    )
    # What the file claims to be (its name, its content type) proves nothing: look at the content.
    found = image_format(upload)
    if found is None:
        raise not_an_image
    if found in ("PNG", "JPEG"):
        try:
            convert_to_webp(upload)
        except (OSError, ValueError, Image.DecompressionBombError):
            raise not_an_image from None
    # A GIF keeps its animation and its format; the others are WebP.
    upload.name = MarkdownImage.filename("gif" if found == "GIF" else "webp")
    return MarkdownImage.objects.create(
        file=upload,
        uploaded_by=user if user is not None and user.is_authenticated else None,
    )
