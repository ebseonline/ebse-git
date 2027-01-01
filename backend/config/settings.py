from datetime import timedelta
from pathlib import Path
import os
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


# Empty environment variables count as "not set" and fall back to the default.

def env_str(name, default=""):
    return os.getenv(name) or default


def env_list(name, default=""):
    return [item.strip() for item in env_str(name, default).split(",") if item.strip()]


def env_int(name, default):
    return int(env_str(name, str(default)))


def env_bool(name, default=False):
    return env_str(name, str(default)).lower() == "true"


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env_bool("DJANGO_DEBUG")

# Comma-separated host names. Defaults to "*" so existing deployments keep working;
# set it explicitly per environment (e.g. "ebse-api.onrender.com").
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*")

# Base URL of the React app; used to build links in emails (verify email, reset password).
FRONTEND_URL = env_str("FRONTEND_URL", "http://localhost:5173").rstrip("/")

# Payments: only the test provider ("mock") exists until EBSE chooses a real one. No money moves.
PAYMENT_PROVIDER = env_str("PAYMENT_PROVIDER", "mock")


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third-party apps
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "drf_spectacular",

    #ebse apps
    "apps.users",
    "apps.core",
    "apps.creators",
    "apps.catalog",
    "apps.requirements",
    "apps.quotations",
    "apps.messaging",
    "apps.orders",
    "apps.payments",
]

MIDDLEWARE = [
    # Must stay above any middleware that can return a response (WhiteNoise, CommonMiddleware).
    "corsheaders.middleware.CorsMiddleware",
    'django.middleware.security.SecurityMiddleware',
    "whitenoise.middleware.WhiteNoiseMiddleware",
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST"),
        "PORT": os.getenv("DB_PORT"),
    }
}


# Authentication

AUTH_USER_MODEL = "users.User"

AUTHENTICATION_BACKENDS = [
    "apps.users.backends.UsernameOrEmailBackend",
]

# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Seconds a password reset link stays valid.
PASSWORD_RESET_TIMEOUT = env_int("PASSWORD_RESET_TIMEOUT", 60 * 60)

# Seconds an email verification link stays valid.
EMAIL_VERIFICATION_TIMEOUT = env_int("EMAIL_VERIFICATION_TIMEOUT", 3 * 24 * 60 * 60)


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / "staticfiles"


# Media (user uploads, e.g. listing images)
# MEDIA_STORAGE=local  -> files under backend/media/ (development only; served by Django in DEBUG)
# MEDIA_STORAGE=s3     -> S3-compatible object storage (staging/production, e.g. Supabase Storage)

MEDIA_STORAGE = env_str("MEDIA_STORAGE", "local").lower()
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

if MEDIA_STORAGE == "s3":
    from botocore.config import Config as _BotoConfig

    _s3 = {
        "bucket_name": env_str("MEDIA_S3_BUCKET"),
        "endpoint_url": env_str("MEDIA_S3_ENDPOINT_URL"),
        "region_name": env_str("MEDIA_S3_REGION"),
        "access_key": env_str("MEDIA_S3_ACCESS_KEY_ID"),
        "secret_key": env_str("MEDIA_S3_SECRET_ACCESS_KEY"),
        # Public base for file URLs, without scheme, e.g.
        # "<project>.supabase.co/storage/v1/object/public/<bucket>"
        "custom_domain": env_str("MEDIA_PUBLIC_DOMAIN"),
    }
    _missing = [name for name, value in _s3.items() if not value]
    if _missing:
        raise ImproperlyConfigured(
            "MEDIA_STORAGE=s3 requires: MEDIA_S3_BUCKET, MEDIA_S3_ENDPOINT_URL, MEDIA_S3_REGION, "
            "MEDIA_S3_ACCESS_KEY_ID, MEDIA_S3_SECRET_ACCESS_KEY, MEDIA_PUBLIC_DOMAIN "
            f"(missing: {', '.join(_missing)})."
        )
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            **_s3,
            "addressing_style": "path",
            "signature_version": "s3v4",
            "querystring_auth": False,  # public bucket: plain, cacheable URLs
            "default_acl": None,
            "file_overwrite": False,
            # S3-compatible providers may reject the checksum headers newer boto3 sends by default.
            "client_config": _BotoConfig(
                s3={"addressing_style": "path"},
                signature_version="s3v4",
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        },
    }
elif MEDIA_STORAGE != "local":
    raise ImproperlyConfigured("MEDIA_STORAGE must be 'local' or 's3'.")


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration
# EMAIL_DELIVERY picks how emails (verification, password reset, notifications) are sent:
#   console (default) printed to the server log, nothing is sent. Development only.
#   smtp    an SMTP server, e.g. Gmail with an app password. Local use: Render's free plan
#           blocks outgoing SMTP.
#   brevo   Brevo's HTTPS API. Works on Render.

EMAIL_DELIVERY = env_str("EMAIL_DELIVERY", "console").lower()
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "EBSE <no-reply@localhost>")
# Where replies to EBSE emails go (optional), e.g. the team's mailbox.
EMAIL_REPLY_TO = env_list("EMAIL_REPLY_TO")
_email_timeout = env_int("EMAIL_TIMEOUT", 10)


def _require_email_settings(*names):
    missing = [name for name in names if not env_str(name)]
    if missing:
        raise ImproperlyConfigured(f"EMAIL_DELIVERY={EMAIL_DELIVERY} requires: {', '.join(missing)}.")


if EMAIL_DELIVERY == "console":
    _mailer = {"BACKEND": "apps.core.mail.ReadableConsoleEmailBackend"}
elif EMAIL_DELIVERY == "smtp":
    _require_email_settings("DEFAULT_FROM_EMAIL", "EMAIL_HOST_USER", "EMAIL_HOST_PASSWORD")
    _mailer = {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": env_str("EMAIL_HOST", "smtp.gmail.com"),
            "port": env_int("EMAIL_PORT", 587),
            "username": env_str("EMAIL_HOST_USER"),
            # Gmail shows app passwords in groups of four; the spaces are not part of it.
            "password": env_str("EMAIL_HOST_PASSWORD").replace(" ", ""),
            "use_tls": env_bool("EMAIL_USE_TLS", True),
            "timeout": _email_timeout,
        },
    }
elif EMAIL_DELIVERY == "brevo":
    _require_email_settings("DEFAULT_FROM_EMAIL", "BREVO_API_KEY")
    _mailer = {
        "BACKEND": "apps.core.mail.BrevoEmailBackend",
        "OPTIONS": {"api_key": env_str("BREVO_API_KEY"), "timeout": _email_timeout},
    }
else:
    raise ImproperlyConfigured("EMAIL_DELIVERY must be 'console', 'smtp' or 'brevo'.")

MAILERS = {"default": _mailer}


# CORS
# Comma-separated list of frontend origins allowed to call the API,
# e.g. "https://ebse-staging.vercel.app". Local Vite origins are added in DEBUG.

CORS_ALLOWED_ORIGINS = env_list("DJANGO_CORS_ALLOWED_ORIGINS")

if DEBUG:
    CORS_ALLOWED_ORIGINS += [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

CORS_URLS_REGEX = r"^/api/.*$"


# Security (HTTPS-aware when DEBUG is off)

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

if not DEBUG:
    # Render terminates TLS at its proxy and forwards the original scheme in this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Opt-in: the platform already redirects to HTTPS, and internal health checks use plain HTTP.
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT")
    # Opt-in: enable once the final domain is settled (HSTS is cached by browsers).
    SECURE_HSTS_SECONDS = env_int("DJANGO_SECURE_HSTS_SECONDS", 0)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS")
    SECURE_HSTS_PRELOAD = False


# Django REST Framework

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "token_refresh": "30/min",
        "register": "5/hour",
        "password_reset": "5/hour",
        "password_change": "10/hour",
        "email_verify": "20/hour",
        "email_resend": "3/hour",
        "listing_write": "120/hour",
        "category_create": "10/hour",
        "image_upload": "120/hour",
        "requirement_create": "20/hour",
        "quotation_send": "60/hour",
        "message_send": "30/min",
    },
    # Number of trusted proxies in front of the app (Render: 1); used to read the client IP.
    "NUM_PROXIES": env_int("NUM_PROXIES", 0 if DEBUG else 1),
}

if DEBUG:
    # Lets the browsable API be used after logging into the Django admin.
    REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"].append(
        "rest_framework.authentication.SessionAuthentication"
    )


# JWT (djangorestframework-simplejwt)

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env_int("JWT_ACCESS_MINUTES", 15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env_int("JWT_REFRESH_DAYS", 7)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "SIGNING_KEY": os.getenv("DJANGO_JWT_SIGNING_KEY") or SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# Where the refresh token travels between API and browser: "body" (JSON) for now.
# A "cookie" mode (HttpOnly) is planned once EBSE has its own domain; see apps/users/token_transport.py.
AUTH_REFRESH_TRANSPORT = env_str("AUTH_REFRESH_TRANSPORT", "body")


# API schema / docs (drf-spectacular)

SPECTACULAR_SETTINGS = {
    "TITLE": "EBSE API",
    "DESCRIPTION": "Everyone Buys. Everyone Sells.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": [
        "rest_framework.permissions.AllowAny" if DEBUG else "rest_framework.permissions.IsAdminUser"
    ],
    # Lets staff open the docs in a browser after logging into the Django admin.
    "SERVE_AUTHENTICATION": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "ENUM_NAME_OVERRIDES": {
        "CategoryKindEnum": "apps.catalog.models.Category.Kind",
        "QuotationLineKindEnum": "apps.quotations.models.QuotationLine.Kind",
        "MessageKindEnum": "apps.messaging.models.Message.Kind",
    },
}


# Tests

TEST_RUNNER = "apps.core.test_runner.EBSETestRunner"
