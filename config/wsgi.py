import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

from planner.data import stations  # noqa: E402

stations()  # Load reference data at startup so the first request is not slower.
