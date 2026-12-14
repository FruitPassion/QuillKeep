from io import BytesIO

from django.utils.translation import gettext_lazy as _
from PIL import Image


def convert_to_webp(image: object) -> None:
    """
    Convert an image to WebP format.

    Args:
        image: A file-like object representing the image to be converted.
    """
    if not hasattr(image, "file"):
        raise ValueError(_("The provided image must have a 'file' attribute."))
    img = Image.open(image.file)
    webp_image_io = BytesIO()
    img.save(webp_image_io, format="WEBP", quality=85)
    webp_image_io.seek(0)
    image.file = webp_image_io
    image.name = image.name.rsplit(".", 1)[0] + ".webp"
    image.size = webp_image_io.getbuffer().nbytes


def optimize_image(field_file, max_width: int = 1920, quality: int = 82) -> None:
    """Re-encodes a freshly uploaded image field as WebP, no wider than ``max_width``.

    Does nothing for an image that is already stored (``_committed``), so it is safe to call on
    every save. Also drops metadata such as the position of a photo.
    """
    if not field_file or getattr(field_file, "_committed", True):
        return
    from django.core.files.base import ContentFile

    field_file.file.seek(0)
    with Image.open(field_file.file) as source:
        image = source.convert("RGBA" if source.mode in ("RGBA", "LA", "P") else "RGB")
    if image.width > max_width:
        height = round(image.height * max_width / image.width)
        image = image.resize((max_width, height), Image.LANCZOS)
    output = BytesIO()
    image.save(output, format="WEBP", quality=quality)
    name = field_file.name.rsplit("/", 1)[-1].rsplit(".", 1)[0] + ".webp"
    field_file.save(name, ContentFile(output.getvalue()), save=False)


def make_thumbnail(field_file, width: int = 480, quality: int = 80) -> bytes:
    """A small WebP of a stored image, no wider than ``width``.

    Raises ``OSError``, ``ValueError`` or ``DecompressionBombError`` when it cannot be read.
    """
    with (
        field_file.storage.open(field_file.name) as stored,
        Image.open(stored) as source,
    ):
        image = source.convert("RGBA" if source.mode in ("RGBA", "LA", "P") else "RGB")
    if image.width > width:
        height = max(1, round(image.height * width / image.width))
        image = image.resize((width, height), Image.LANCZOS)
    output = BytesIO()
    image.save(output, format="WEBP", quality=quality)
    return output.getvalue()
