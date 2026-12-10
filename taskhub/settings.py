"""Pengaturan TaskHub.

Semua rahasia dan konfigurasi lingkungan dibaca dari environment/.env.
Jangan menaruh secret langsung di file ini.
"""

from __future__ import annotations

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name: str, default: str = '') -> list[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(',') if item.strip()]


SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured(
        'DJANGO_SECRET_KEY belum diisi. Salin .env.example menjadi .env.'
    )

DEBUG = env_bool('DJANGO_DEBUG', False)
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'core',
    'accounts',
    'catalog',
    'tasks',
    'chat',
    'moderation',
    'audit',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # WhiteNoise menyajikan file statis langsung dari Gunicorn saat DEBUG=False.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'taskhub.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.navigation',
            ],
        },
    },
]

WSGI_APPLICATION = 'taskhub.wsgi.application'

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
def env_first(*names: str, default: str = '') -> str:
    """Ambil env var pertama yang terisi (mendukung nama lama dan baru)."""
    for name in names:
        value = os.environ.get(name)
        if value not in (None, ''):
            return value
    return default


# Nilai DB_ENGINE yang dianggap PostgreSQL. Nama lama
# ``django.db.backends.postgresql`` tetap didukung agar konfigurasi deploy
# sebelumnya tidak rusak.
POSTGRES_ENGINE_ALIASES = {
    'postgres',
    'postgresql',
    'django.db.backends.postgresql',
}

if os.environ.get('DB_ENGINE', 'sqlite').strip().lower() in POSTGRES_ENGINE_ALIASES:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': env_first('POSTGRES_DB', 'DB_NAME', default='taskhub'),
            'USER': env_first('POSTGRES_USER', 'DB_USER', default='taskhub'),
            'PASSWORD': env_first('POSTGRES_PASSWORD', 'DB_PASSWORD', default=''),
            'HOST': env_first('POSTGRES_HOST', 'DB_HOST', default='127.0.0.1'),
            'PORT': env_first('POSTGRES_PORT', 'DB_PORT', default='5432'),
            'CONN_MAX_AGE': 60,
            'ATOMIC_REQUESTS': False,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            'OPTIONS': {'timeout': 20},
        }
    }

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = 'accounts.User'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 10},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.ScryptPasswordHasher',
]

LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'tasks:list'
LOGOUT_REDIRECT_URL = 'accounts:login'

# ---------------------------------------------------------------------------
# Internationalization
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'id'
TIME_ZONE = 'Asia/Jakarta'
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & media
# ---------------------------------------------------------------------------
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

# WhiteNoise mengompres file statis saat collectstatic. Tanpa ini, Render
# (Gunicorn + DEBUG=False) tidak punya server statis dan CSS/JS akan 404.
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

# Media privat (bukti, dokumen) akan dipindah ke object storage pada fase 3-4.
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---------------------------------------------------------------------------
# Email & situs
# ---------------------------------------------------------------------------
SITE_URL = (
    os.environ.get('SITE_URL')
    or os.environ.get('RENDER_EXTERNAL_URL')
    or 'http://127.0.0.1:8000'
).rstrip('/')
EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend'
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
DEFAULT_FROM_EMAIL = os.environ.get(
    'DEFAULT_FROM_EMAIL', 'TaskHub <no-reply@taskhub.local>'
)

# ---------------------------------------------------------------------------
# Keamanan
# ---------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool('DJANGO_SECURE_SSL_REDIRECT', True)
    # Health check internal platform biasanya memakai HTTP; jangan di-redirect
    # agar status service tidak dianggap down.
    SECURE_REDIRECT_EXEMPT = [r'^health/?$']
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# ---------------------------------------------------------------------------
# Enkripsi & hashing data sensitif
# ---------------------------------------------------------------------------
def normalize_fernet_key(raw: str) -> str:
    """Pastikan nilai env menjadi kunci Fernet yang valid.

    Nilai dari platform deploy sering berupa string acak biasa, bukan kunci
    Fernet base64 32-byte. Jika bukan kunci valid, turunkan kunci deterministik
    dari string tersebut agar enkripsi tetap aman dan konsisten.
    """
    import base64
    import hashlib

    candidate = (raw or '').strip()
    if candidate:
        try:
            decoded = base64.urlsafe_b64decode(candidate.encode())
        except Exception:  # noqa: BLE001 - nilai bukan base64, turunkan kunci
            decoded = b''
        if len(decoded) == 32:
            return candidate
        return base64.urlsafe_b64encode(
            hashlib.sha256(candidate.encode()).digest()
        ).decode()

    if DEBUG:
        # Hanya untuk development. Produksi wajib memakai kunci eksplisit.
        digest = hashlib.sha256(f'{SECRET_KEY}:field-encryption'.encode()).digest()
        return base64.urlsafe_b64encode(digest).decode()
    raise ImproperlyConfigured('FIELD_ENCRYPTION_KEY wajib diisi di produksi.')


FIELD_ENCRYPTION_KEY = normalize_fernet_key(
    os.environ.get('FIELD_ENCRYPTION_KEY', '')
)
HASH_PEPPER = os.environ.get('HASH_PEPPER', '')

if not HASH_PEPPER:
    if DEBUG:
        HASH_PEPPER = f'{SECRET_KEY}:pepper'
    else:
        raise ImproperlyConfigured('HASH_PEPPER wajib diisi di produksi.')

# ---------------------------------------------------------------------------
# Rate limit (format: jumlah/detik)
# ---------------------------------------------------------------------------
LOGIN_RATE_LIMIT = os.environ.get('LOGIN_RATE_LIMIT', '10/900')
CHAT_RATE_LIMIT = os.environ.get('CHAT_RATE_LIMIT', '20/60')
OTP_RATE_LIMIT = os.environ.get('OTP_RATE_LIMIT', '5/3600')
OTP_RESEND_SECONDS = int(os.environ.get('OTP_RESEND_SECONDS', '60'))
OTP_TTL_MINUTES = int(os.environ.get('OTP_TTL_MINUTES', '5'))
OTP_MAX_ATTEMPTS = int(os.environ.get('OTP_MAX_ATTEMPTS', '5'))

# ---------------------------------------------------------------------------
# Aturan domain
# ---------------------------------------------------------------------------
TASK_LISTING_TTL_DAYS = int(os.environ.get('TASK_LISTING_TTL_DAYS', '30'))
TASK_REPORT_HIDE_THRESHOLD = int(os.environ.get('TASK_REPORT_HIDE_THRESHOLD', '3'))
EMAIL_VERIFICATION_MAX_AGE = 60 * 60 * 24 * 3

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'taskhub',
    }
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
}
