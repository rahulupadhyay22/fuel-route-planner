import os
from pathlib import Path

from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
# Nothing is signed or persisted, so a per-process key is fine unless one is supplied.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or get_random_secret_key()
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = ["planner"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]

# All reference data is read-only and lives in memory, so no database is needed.
DATABASES = {}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
USE_TZ = True

# OpenStreetMap's tile servers require a Referer; Django's default would strip it.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# --- Fuel planner ---
FUEL_PRICES_CSV = BASE_DIR / "fuel-prices-for-be-assessment.csv"
POSTAL_ZIP = BASE_DIR / "data" / "geonames_us_postal.zip"
OSRM_URL = os.environ.get("OSRM_URL", "https://router.project-osrm.org")
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org")
HTTP_TIMEOUT = 15  # seconds
CACHE_SECONDS = 24 * 60 * 60

MAX_RANGE_MILES = 500
MILES_PER_GALLON = 10
# How far from the route a station may be. Wider values are tried only if no plan exists.
CORRIDOR_MILES = (10, 25, 50)
# A fuel stop is dropped if skipping it costs no more than this many dollars.
MIN_SAVING_PER_STOP = 3.0
