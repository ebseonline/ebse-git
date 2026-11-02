"""Validation and normalisation of uploaded images (listings, creator photos, portfolio).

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


def _invalid(message):
    return DomainError(message, code="invalid_image", errors={"image": [message]})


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


def process_image(upload, *, full_size=(1600, 1600), thumbnail_size=(480, 480), square_thumbnail=False):
    """Returns (image_file, thumbnail_file) as ContentFiles named <uuid>.jpg / <uuid>_thumb.jpg."""
    image = _open(upload)
    name = uuid.uuid4().hex
    return (
        ContentFile(_encode(image, full_size), name=f"{name}.jpg"),
        ContentFile(_encode(image, thumbnail_size, square=square_thumbnail), name=f"{name}_thumb.jpg"),
    )
