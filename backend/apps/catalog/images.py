"""Validation and normalisation of uploaded listing images.

Every upload is decoded and re-encoded as JPEG. That removes embedded metadata (phone photos
carry GPS coordinates), neutralises malformed files, and keeps sizes predictable.
"""

import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.core.exceptions import DomainError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # ~40 MP; guards against decompression bombs
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
FULL_SIZE = (1600, 1600)
THUMBNAIL_SIZE = (480, 480)


def _invalid(message):
    return DomainError(message, code="invalid_image", errors={"image": [message]})


def _encode(image, max_size):
    copy = image.copy()
    copy.thumbnail(max_size, Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=85, optimize=True)
    return buffer.getvalue()


def process_upload(upload):
    """Returns (image_file, thumbnail_file) as ContentFiles named <uuid>.jpg / <uuid>_thumb.jpg."""
    if upload.size > MAX_UPLOAD_BYTES:
        raise _invalid("Images must be 5 MB or smaller.")

    try:
        image = Image.open(upload)
        if image.format not in ALLOWED_FORMATS:
            raise _invalid("Upload a JPEG, PNG or WebP image.")
        if image.width * image.height > MAX_PIXELS:
            raise _invalid("This image is too large. Please upload a smaller one.")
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
        image = background
    else:
        image = image.convert("RGB")

    name = uuid.uuid4().hex
    return (
        ContentFile(_encode(image, FULL_SIZE), name=f"{name}.jpg"),
        ContentFile(_encode(image, THUMBNAIL_SIZE), name=f"{name}_thumb.jpg"),
    )
