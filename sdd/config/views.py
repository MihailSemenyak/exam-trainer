import logging
import json
import os
import subprocess
import sys

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@require_GET
def home(request):
    return render(request, "home.html")


@never_cache
@require_GET
def readiness(request):
    """Database/schema readiness; disposable cache is not a readiness dependency."""
    database = connection.settings_dict
    environment = {**os.environ, **{
        key: str(database[field]) for key, field in {
            "POSTGRES_DB": "NAME", "POSTGRES_USER": "USER", "POSTGRES_PASSWORD": "PASSWORD",
            "DB_HOST": "HOST", "DB_PORT": "PORT",
        }.items()
    }}
    try:
        probe = subprocess.run([sys.executable, "-m", "config.db_readiness"],
            cwd=settings.BASE_DIR, env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, timeout=settings.DB_READINESS_TIMEOUT, check=True)
        status = json.loads(probe.stdout)["status"]
        if status not in {"ready", "migrations_pending", "unavailable"}:
            status = "unavailable"
    except (subprocess.SubprocessError, OSError, ValueError, KeyError):
        logger.warning("Database readiness check unavailable")
        status = "unavailable"
    return JsonResponse({"status": status}, status=200 if status == "ready" else 503)
