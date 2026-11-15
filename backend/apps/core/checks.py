from django.conf import settings
from django.core import checks

DEV_ONLY_EMAIL_BACKENDS = {"apps.core.mail.ReadableConsoleEmailBackend"}


@checks.register(checks.Tags.compatibility, deploy=True)
def check_media_storage(app_configs, **kwargs):
    """Local media storage loses uploads on redeploy and isn't served when DEBUG is off."""
    if getattr(settings, "MEDIA_STORAGE", "local") == "local":
        return [
            checks.Error(
                "MEDIA_STORAGE is 'local': uploaded images are stored on the server's disk.",
                hint="Set MEDIA_STORAGE=s3 and the MEDIA_S3_* variables so uploads survive redeploys.",
                id="core.E002",
            )
        ]
    return []


@checks.register(checks.Tags.compatibility, deploy=True)
def check_dev_email_backend(app_configs, **kwargs):
    """Same safeguard as Django's mail.E001, for EBSE's own development email backend."""
    errors = []
    for alias, config in getattr(settings, "MAILERS", {}).items():
        if config.get("BACKEND") in DEV_ONLY_EMAIL_BACKENDS:
            errors.append(
                checks.Error(
                    f"Your MAILERS setting uses a development-only email backend in the {alias!r} entry "
                    f"({config['BACKEND']}).",
                    hint="Set EMAIL_DELIVERY to smtp or brevo (see docs/deployment/staging.md), otherwise email will not be sent.",
                    id="core.E001",
                )
            )
    return errors
