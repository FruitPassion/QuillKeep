import re
from urllib.parse import urlparse

from django.conf import settings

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
