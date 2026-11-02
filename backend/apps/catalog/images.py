"""Listing photos: the shared, safe image pipeline (see apps.core.images) at listing sizes."""

from apps.core.images import process_image


def process_upload(upload):
    """Returns (image_file, thumbnail_file): full size up to 1600 px, thumbnail up to 480 px."""
    return process_image(upload, full_size=(1600, 1600), thumbnail_size=(480, 480))
