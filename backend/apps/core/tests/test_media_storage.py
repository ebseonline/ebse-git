import io
import tempfile
from unittest import mock

from django.core.files.storage import InMemoryStorage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.catalog.tests.helpers import image_file
from apps.core import images
from apps.core.exceptions import DomainError
from apps.core.testing import APITestBase
from apps.creators.tests.test_creators import make_profile

LOCAL_DISK = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": tempfile.gettempdir()},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


class DeployedOnLocalDiskTests(APITestBase):
    """A deployed server without object storage must say so, not accept photos and lose them."""

    @override_settings(STORAGES=LOCAL_DISK, DEBUG=False)
    def test_upload_is_refused_and_nothing_is_saved(self):
        profile = make_profile()
        self.authenticate(profile.user)
        for name in ("creators-me-photo", "creators-me-portfolio"):
            with self.assertLogs("apps.core.images", "ERROR"):
                response = self.client.post(reverse(name), {"image": image_file()}, format="multipart")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.data["code"], "uploads_unavailable")
        profile.refresh_from_db()
        self.assertFalse(profile.photo)
        self.assertEqual(profile.portfolio.count(), 0)
        with self.assertRaisesMessage(CommandError, "MEDIA_STORAGE=s3"):
            call_command("check_media_storage", stdout=io.StringIO())

    @override_settings(STORAGES=LOCAL_DISK, DEBUG=True)
    def test_allowed_in_development(self):
        self.assertFalse(images.uploads_would_be_lost())


class StorageFailureTests(TestCase):
    def test_failed_file_deletion_does_not_break_the_request(self):
        file = mock.Mock(name="stored")
        file.name = "creators/x.jpg"
        file.storage.delete.side_effect = OSError("bucket down")
        with self.assertLogs("apps.core.images", "ERROR"), self.captureOnCommitCallbacks(execute=True):
            images.delete_files_later(file, None)


class LargePhotoTests(SimpleTestCase):
    def test_large_jpeg_is_decoded_at_reduced_size(self):
        upload = image_file("big.jpg", size=(6400, 4800), fmt="JPEG")
        self.assertEqual(images._open(upload).size, (3200, 2400))  # a quarter of the memory

    def test_rotation_is_kept(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # taken in portrait
        full, _ = images.process_image(image_file("p.jpg", size=(6400, 4800), fmt="JPEG", exif=exif))
        self.assertEqual(Image.open(full).size, (1200, 1600))


@override_settings(MEDIA_STORAGE="s3")
class CheckCommandTests(SimpleTestCase):
    def run_check(self, **opened):
        storage = InMemoryStorage(base_url="https://media.example/")
        with (
            mock.patch("apps.core.management.commands.check_media_storage.default_storage", storage),
            mock.patch("urllib.request.urlopen", **opened),
        ):
            out = io.StringIO()
            try:
                call_command("check_media_storage", stdout=out)
            finally:
                self.assertEqual(storage.listdir("checks")[1], [])  # always cleans up
            return out.getvalue()

    def test_reports_a_private_bucket(self):
        with self.assertRaisesMessage(CommandError, "can't be opened publicly"):
            self.run_check(side_effect=OSError("HTTP 400"))

    def test_reports_success(self):
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), (10, 20, 80)).save(buffer, format="JPEG")
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = buffer.getvalue()
        self.assertIn("OK: photos can be uploaded", self.run_check(return_value=response))
