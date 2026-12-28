"""Prisma reads DATABASE_URL from the process or Django's backend/.env."""
import os
from threading import RLock

from django.core.exceptions import ImproperlyConfigured
from prisma import Prisma

_client = None
_lock = RLock()


def get_prisma() -> Prisma:
    global _client
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url.startswith(("postgresql://", "postgres://")):
        raise ImproperlyConfigured("Set DATABASE_URL in backend/.env or the server environment.")
    with _lock:
        if _client is None:
            _client = Prisma(datasource={"url": url}, use_dotenv=False)
        if not _client.is_connected():
            _client.connect()
        return _client


def disconnect_prisma():
    global _client
    with _lock:
        if _client and _client.is_connected():
            _client.disconnect()
        _client = None
