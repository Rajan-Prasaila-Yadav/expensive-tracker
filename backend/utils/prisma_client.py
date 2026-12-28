"""Prisma reads DATABASE_URL from the process or Django's backend/.env."""
import os
import logging
from threading import RLock

from django.core.exceptions import ImproperlyConfigured
from prisma import Prisma

_client = None
_lock = RLock()


def get_prisma() -> Prisma:
    global _client
    url = os.environ.get("DATABASE_URL", "").strip()
    if len(url) >= 2 and url[0] in ("'", '"') and url[-1] == url[0]:
        url = url[1:-1].strip()
    if not url.startswith(("postgresql://", "postgres://")):
        raise ImproperlyConfigured("Set DATABASE_URL in backend/.env or the server environment.")
    with _lock:
        if _client is None or not _client.is_connected():
            # The schema reads DATABASE_URL directly. Never cache a failed startup.
            os.environ["DATABASE_URL"] = url
            candidate = Prisma(use_dotenv=False)
            try:
                candidate.connect()
            except Exception as exc:
                logging.getLogger(__name__).error("Database startup failed (%s)", type(exc).__name__)
                raise
            _client = candidate
        return _client


def disconnect_prisma():
    global _client
    with _lock:
        if _client and _client.is_connected():
            _client.disconnect()
        _client = None
