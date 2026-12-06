"""Minimal Django project to try uzpay against the Click / Payme sandboxes.

All settings come from environment variables:

    PAYME_MERCHANT_ID   cashbox id from merchant.payme.uz
    PAYME_KEY           TEST KEY for the sandbox, KEY in production
    PAYME_TEST          "1" -> checkout links go to test.paycom.uz (default "1")
    CLICK_SERVICE_ID, CLICK_MERCHANT_ID, CLICK_SECRET_KEY
    DJANGO_ALLOWED_HOSTS  comma separated, e.g. "uzpay-test.example.uz"
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "demo-only-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "uzpay.contrib.django",
    "shop",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]
ROOT_URLCONF = "demo.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
}]
WSGI_APPLICATION = "demo.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
STATIC_URL = "static/"

PAYME_MERCHANT_ID = os.environ.get("PAYME_MERCHANT_ID", "")
PAYME_KEY = os.environ.get("PAYME_KEY", "")
PAYME_TEST = os.environ.get("PAYME_TEST", "1") == "1"
CLICK_SERVICE_ID = os.environ.get("CLICK_SERVICE_ID", "0")
CLICK_MERCHANT_ID = os.environ.get("CLICK_MERCHANT_ID", "0")
CLICK_SECRET_KEY = os.environ.get("CLICK_SECRET_KEY", "")
