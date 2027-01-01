"""Validation and normalisation of uploaded images (listings, creator photos, portfolio).

Every upload is decoded and re-encoded as JPEG. That removes embedded metadata (phone photos
carry GPS coordinates), neutralises malformed files, and keeps sizes predictable.
"""

import io
import logging
import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, default_storage
from django.db import transaction
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import status

from apps.core.exceptions import DomainError

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # ~40 MP; guards against decompression bombs
MAX_STORED_SIZE = (1600, 1600)
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def _invalid(message):
    return DomainError(message, code="invalid_image", errors={"image": [message]})


def uploads_would_be_lost():
    """True on a deployed server that still keeps uploads on its own disk: nothing serves them
    there (every photo is a 404) and the disk is wiped on each deploy or restart.
    """
    return not settings.DEBUG and isinstance(default_storage, FileSystemStorage)


def _require_storage():
    if uploads_would_be_lost():
        logger.error("Photo upload refused: set MEDIA_STORAGE=s3 and MEDIA_S3_* (docs/deployment/staging.md).")
        raise DomainError(
            "Photo uploads aren't available right now. Please try again later.",
            code="uploads_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def delete_files_later(*files):
    """Remove stored files once the database change is committed. The change already succeeded, so
    a storage problem is logged (leaving an unused file) instead of failing the request.
    """
    targets = [(f.storage, f.name) for f in files if f]  # captures the names now

    def delete():
        for storage, name in targets:
            try:
                storage.delete(name)
            except Exception:
                logger.exception("Could not delete stored file %s", name)

    transaction.on_commit(delete)


def _encode(image, max_size, square=False):
    copy = ImageOps.fit(image, max_size, Image.Resampling.LANCZOS) if square else image.copy()
    if not square:
        copy.thumbnail(max_size, Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=85, optimize=True)
    return buffer.getvalue()


def _open(upload):
    if upload.size > MAX_UPLOAD_BYTES:
        raise _invalid("Images must be 5 MB or smaller.")
    try:
        image = Image.open(upload)
        if image.format not in ALLOWED_FORMATS:
            raise _invalid("Upload a JPEG, PNG or WebP image.")
        if image.width * image.height > MAX_PIXELS:
            raise _invalid("This image is too large. Please upload a smaller one.")
        # Decode large JPEGs at a reduced scale: a 40 MP photo otherwise needs several 120 MB
        # buffers, too much for a small server. Ignored for other formats.
        image.draft("RGB", MAX_STORED_SIZE)
        image = ImageOps.exif_transpose(image)  # apply rotation before the metadata is dropped
        image.load()
    except DomainError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise _invalid("This file isn't a valid image.")

    if image.mode in ("RGBA", "LA", "P"):
        # Flatten transparency onto white; JPEG has no alpha channel.
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def process_image(upload, *, full_size=MAX_STORED_SIZE, thumbnail_size=(480, 480), square_thumbnail=False):
    """Returns (image_file, thumbnail_file) as ContentFiles named <uuid>.jpg / <uuid>_thumb.jpg."""
    _require_storage()
    image = _open(upload)
    name = uuid.uuid4().hex
    return (
        ContentFile(_encode(image, full_size), name=f"{name}.jpg"),
        ContentFile(_encode(image, thumbnail_size, square=square_thumbnail), name=f"{name}_thumb.jpg"),
    )
