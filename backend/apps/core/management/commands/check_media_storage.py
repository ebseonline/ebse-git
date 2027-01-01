"""Check that uploaded photos are really stored and can be opened.

    python manage.py check_media_storage

Saves a tiny test image through the configured storage, opens it at its public address the way a
visitor's browser would, then deletes it. Never prints keys. build.sh runs it on every deploy.
"""

import io
import urllib.request

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from apps.core.images import uploads_would_be_lost


class Command(BaseCommand):
    help = "Upload, open and delete a test image in the configured media storage (MEDIA_STORAGE)."

    def handle(self, *args, **options):
        self.stdout.write(f"Media storage: {settings.MEDIA_STORAGE}")
        if uploads_would_be_lost():
            raise CommandError(
                "Photos can't be uploaded: MEDIA_STORAGE is 'local' on a deployed server. "
                "Set MEDIA_STORAGE=s3 and the MEDIA_S3_* variables (docs/deployment/staging.md, 1.1)."
            )

        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), (10, 20, 80)).save(buffer, format="JPEG")
        content = buffer.getvalue()
        try:
            name = default_storage.save("checks/media-check.jpg", ContentFile(content))
        except Exception as error:
            raise CommandError(f"Saving failed (check the bucket, endpoint, region and keys): {error}") from error

        try:
            url = default_storage.url(name)
            self.stdout.write(f"Saved. Public address: {url}")
            if settings.MEDIA_STORAGE == "local":
                self.stdout.write(self.style.SUCCESS("OK: saved to the local media folder (development)."))
                return
            try:
                with urllib.request.urlopen(url, timeout=15) as response:
                    received = response.read()
            except Exception as error:
                raise CommandError(
                    "Saved, but it can't be opened publicly. Is the bucket public and "
                    f"MEDIA_PUBLIC_DOMAIN right? ({error})"
                ) from error
            if received != content:
                raise CommandError("Saved, but the public address returns something else. Check MEDIA_PUBLIC_DOMAIN.")
            self.stdout.write(self.style.SUCCESS("OK: photos can be uploaded and opened."))
        finally:
            try:
                default_storage.delete(name)
            except Exception as error:
                self.stderr.write(f"The test image {name} could not be deleted: {error}")
