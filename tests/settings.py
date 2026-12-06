SECRET_KEY = "tests"
DEBUG = True
USE_TZ = True
ROOT_URLCONF = "tests.django_urls"
INSTALLED_APPS = ["uzpay.contrib.django"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
