"""The small image of a map, shown in the list of the maps."""

import logging

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image

from core.utils.convert import make_thumbnail

logger = logging.getLogger(__name__)


def refresh(map_) -> None:
    """Makes the thumbnail of ``map_`` anew from its stored image, and drops the former one.

    An image that is missing or cannot be read leaves the map without a thumbnail: the list shows
    an icon instead, and saving the map is never refused for it.
    """
    former = map_.thumbnail.name
    try:
        content = make_thumbnail(map_.image)
    except FileNotFoundError:
        logger.info("No thumbnail for the map %s: its image is missing", map_.pk)
        map_.thumbnail = ""
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        logger.warning("No thumbnail for the map %s: %s", map_.pk, error)
        map_.thumbnail = ""
    else:
        stem = map_.image.name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        map_.thumbnail.save(f"{stem}.webp", ContentFile(content), save=False)
    # Not saved again: nothing else changed, and the signals have run already.
    type(map_)._default_manager.filter(pk=map_.pk).update(thumbnail=map_.thumbnail.name)
    if former and former != map_.thumbnail.name:
        storage = map_.thumbnail.storage
        transaction.on_commit(lambda: storage.delete(former))
