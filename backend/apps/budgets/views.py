from decimal import Decimal

from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status
from utils.auth_helper import get_authenticated_user_id
from utils.ledger import bounds, day, eligible, local_day, midnight, money
from utils.prisma_client import get_prisma


def serialize(b, expenses):
    spent = sum((t.amount for t in expenses if eligible(t, b)), Decimal(0))
    return {
        "id": b.id, "period": b.period, "categoryId": b.categoryId,
        "limit": float(b.limitAmount), "spent": float(spent),
        "startDate": day(b.startDate).isoformat(), "endDate": day(b.endDate).isoformat(),
        "category": {"name": b.category.name, "icon": b.category.icon,
                     "color": b.category.color} if b.category else None,
    }


def expenses(db, uid):
    return db.transaction.find_many(where={"userId": uid, "type": "expense", "status": "completed"})


def save(request, pk=None):
    db = get_prisma()
    uid = request.user.id
    d = request.data
    with db.tx() as tx:
        # Serialize conflicting range checks for each owner.
        tx.query_raw('SELECT id FROM users WHERE id = $1 FOR UPDATE', uid)
        old = tx.budget.find_first(where={"userId": uid, "id": pk}) if pk else None
        if pk and not old:
            return Response({"error": "Budget not found"}, status=404)
        category = d.get("categoryId", old.categoryId if old else None)
        if not category or not tx.category.find_first(where={
            "id": category, "userId": uid, "type": {"in": ["expense", "all"]},
        }):
            raise ValidationError({"error": "Choose an expense category you own."})
        period = d.get("period", old.period if old else "monthly")
        start, end = bounds(local_day(request.user), period)
        if old and period == old.period:
            start, end = day(old.startDate), day(old.endDate)
        start, end = day(d.get("startDate", start)), day(d.get("endDate", end))
        if end < start:
            raise ValidationError({"error": "End date precedes start date."})
        overlap = {"userId": uid, "categoryId": category,
                   "startDate": {"lte": midnight(end)}, "endDate": {"gte": midnight(start)}}
        if pk:
            overlap["id"] = {"not": pk}
        if tx.budget.find_first(where=overlap):
            return Response({"error": "An existing budget covers this category and date range."}, status=409)
        data = {"categoryId": category, "period": period, "startDate": midnight(start),
                "endDate": midnight(end), "limitAmount": money(d.get("limit", old.limitAmount if old else None))}
        if pk:
            b = tx.budget.update(where={"id": pk}, data=data, include={"category": True})
        else:
            b = tx.budget.create(data={"userId": uid, **data}, include={"category": True})
        result = serialize(b, expenses(tx, uid))
    return Response(result, status=200 if pk else 201)


class BudgetListCreateView(APIView):
    def get(self, request):
        db = get_prisma()
        where = {"userId": request.user.id}
        period = request.query_params.get("period")
        if period and period != "all":
            where["period"] = period
        rows = db.budget.find_many(where=where, include={"category": True})
        txs = expenses(db, request.user.id)
        return Response([serialize(b, txs) for b in rows])

    def post(self, request):
        return save(request)


class BudgetDetailView(APIView):
    def put(self, request, pk):
        return save(request, pk)

    def delete(self, request, pk):
        db = get_prisma()
        user_id = get_authenticated_user_id(request)
        existing = db.budget.find_unique(where={'id': pk}) if user_id else None
        if not existing or existing.userId != user_id:
            return Response({"error": "Budget not found"}, status=status.HTTP_404_NOT_FOUND)
        db.budget.delete(where={'id': pk})
        return Response({'message': 'Budget deleted'}, status=status.HTTP_200_OK)
