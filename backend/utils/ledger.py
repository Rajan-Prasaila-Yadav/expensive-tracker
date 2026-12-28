"""Shared financial rules. Store dates as calendar days and money as Decimal."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers
from rest_framework.exceptions import ValidationError


def money(value, minimum=Decimal("0.01")):
    return serializers.DecimalField(max_digits=12, decimal_places=2, min_value=minimum).run_validation(value)


def local_day(user):
    try:
        return datetime.now(ZoneInfo(user.timezone or "UTC")).date()
    except (ZoneInfoNotFoundError, ValueError):
        return datetime.now(ZoneInfo("UTC")).date()


def day(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return serializers.DateField().run_validation(value)


def midnight(value):
    return datetime.combine(day(value), datetime.min.time())


def bounds(today, period):
    if period == "weekly":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if period == "yearly":
        return today.replace(month=1, day=1), today.replace(month=12, day=31)
    if period != "monthly":
        raise ValidationError({"period": "Use weekly, monthly or yearly."})
    start = today.replace(day=1)
    return start, (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def eligible(row, budget):
    return (row.type == "expense" and row.status == "completed"
            and row.categoryId == budget.categoryId
            and day(budget.startDate) <= day(row.date) <= day(budget.endDate))


def validate_transaction(db, owner, data, existing=None):
    def field(key, default=None):
        return data.get(key, getattr(existing, key, default))

    title = field("title")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError({"title": "Enter a title."})
    kind = field("type", "expense")
    state = field("status", "completed")
    if kind not in ("income", "expense", "transfer") or state not in ("completed", "pending", "failed", "cleared"):
        raise ValidationError({"error": "Unknown transaction type or status."})
    data["title"] = title.strip()
    data["amount"] = money(field("amount"))
    if "date" in data:
        data["date"] = day(data["date"]).isoformat()
    if "time" in data:
        data["time"] = serializers.TimeField().run_validation(data["time"]).strftime("%H:%M")
    method = field("paymentMethodId")
    for key in ("paymentMethodId", "categoryId", "sourceId", "toMethodId"):
        if data.get(key) is not None and not isinstance(data[key], str):
            raise ValidationError({key: "Expected an identifier."})
    if "notes" in data and data["notes"] is not None and not isinstance(data["notes"], str):
        raise ValidationError({"notes": "Expected text."})
    if method and not db.paymentmethod.find_first(where={"id": method, "userId": owner}):
        raise ValidationError({"paymentMethodId": "Choose your own payment method."})
    category = field("categoryId") or data.get("sourceId")
    if category:
        cat = db.category.find_first(where={"id": category, "userId": owner})
        if not cat or cat.type not in (kind, "all"):
            raise ValidationError({"categoryId": "Choose a matching category for this account."})
    tags = list(serializers.ListField(child=serializers.CharField()).run_validation(field("tags", [])))
    targets = [tag[3:] for tag in tags if tag.startswith("to:")]
    target = None
    if kind == "transfer":
        target = data.get("toMethodId") or (targets[0] if len(targets) == 1 else None)
        if (not method or not target or target == method or
                not db.paymentmethod.find_first(where={"id": target, "userId": owner})):
            raise ValidationError({"error": "Choose two different payment methods you own."})
    data["tags"] = [tag for tag in tags if not tag.startswith("to:")]
    if target:
        data["tags"].append("to:" + target)
    data["fromMethodId"] = method if target else None
    data["toMethodId"] = target
    return data
