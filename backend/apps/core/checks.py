from django.conf import settings
from django.core import checks

DEV_ONLY_EMAIL_BACKENDS = {"apps.core.mail.ReadableConsoleEmailBackend"}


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
                    hint="Set DJANGO_EMAIL_BACKEND to a production email backend, otherwise email will not be sent.",
                    id="core.E001",
                )
            )
    return errors
