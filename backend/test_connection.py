"""Read-only connection check that never prints connection strings or personal data."""
import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def main():
    django.setup()
    from utils.prisma_client import get_prisma, disconnect_prisma
    try:
        db = get_prisma()
        db.query_raw("SELECT 1")
        db.query_raw("SELECT id FROM devices LIMIT 0")
        db.query_raw("SELECT from_method_id, to_method_id FROM transactions LIMIT 0")
        db.query_raw("SELECT start_date, end_date FROM budgets LIMIT 0")
        print("Database connection and required table checks passed.")
    finally:
        disconnect_prisma()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"Database check failed ({type(exc).__name__}). Check configuration and schema.") from None
