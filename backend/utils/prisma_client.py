"""Prisma reads DATABASE_URL from the process or Django's backend/.env."""
import os
import time
import logging
from threading import RLock

from django.core.exceptions import ImproperlyConfigured
from prisma import Prisma

logger = logging.getLogger(__name__)
_client = None
_lock = RLock()
_MAX_CONNECT_ATTEMPTS = 3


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
            last_exc = None
            for attempt in range(1, _MAX_CONNECT_ATTEMPTS + 1):
                candidate = Prisma(use_dotenv=False)
                try:
                    candidate.connect()
                    _client = candidate
                    return _client
                except Exception as exc:
                    last_exc = exc
                    try:
                        if candidate.is_connected():
                            candidate.disconnect()
                    except Exception:
                        pass
                    logger.warning(
                        "Database startup attempt %d/%d failed (%s)",
                        attempt,
                        _MAX_CONNECT_ATTEMPTS,
                        type(exc).__name__,
                    )
                    if attempt < _MAX_CONNECT_ATTEMPTS:
                        time.sleep(0.3 * attempt)
            logger.error("Database startup failed (%s)", type(last_exc).__name__)
            raise last_exc
        return _client


def disconnect_prisma():
    global _client
    with _lock:
        if _client and _client.is_connected():
            _client.disconnect()
        _client = None
