from utils.ledger import eligible, local_day, midnight
from decimal import Decimal
from datetime import datetime, timedelta
from rest_framework.views import APIView
from rest_framework.response import Response
from utils.prisma_client import get_prisma
from utils.auth_helper import get_authenticated_user_id

class OverviewKPIView(APIView):

    def get(self, request):
        db = get_prisma()
        user_id = get_authenticated_user_id(request)
        if not user_id:
            return Response({
                'balance': 0, 'income': 0, 'expense': 0, 'transfer': 0,
                'budgetTotal': 0, 'budgetSpent': 0, 'budgetUsedPct': 0,
                'recentTransactions': []
            })

        txs = db.transaction.find_many(
            where={'userId': user_id, 'status': 'completed'},
            order={'date': 'desc'},
            include={'category': True, 'paymentMethod': True}
        )

        income = sum(t.amount for t in txs if t.type == 'income')
        expense = sum(t.amount for t in txs if t.type == 'expense')
        transfer = sum(t.amount for t in txs if t.type == 'transfer')
        balance = income - expense

        today = midnight(local_day(request.user))
        budgets = db.budget.find_many(where={'userId': user_id, 'startDate': {'lte': today},
                                             'endDate': {'gte': today}})
        budget_total = sum(b.limitAmount for b in budgets)
        budget_spent = sum(t.amount for t in txs if any(eligible(t, b) for b in budgets))
        budget_used_pct = round(budget_spent * 100 / budget_total, 1) if budget_total else 0

        recent = [{
            'id': t.id,
            'type': t.type,
            'title': t.title,
            'amount': float(t.amount),
            'date': t.date.strftime('%Y-%m-%d'),
            'time': t.time,
            'status': t.status,
            'category': {'name': t.category.name, 'icon': t.category.icon, 'color': t.category.color} if t.category else None,
            'paymentMethod': {'name': t.paymentMethod.name, 'icon': t.paymentMethod.icon} if t.paymentMethod else None,
        } for t in txs[:8]]

        return Response({
            'balance': balance,
            'income': income,
            'expense': expense,
            'transfer': transfer,
            'budgetTotal': budget_total,
            'budgetSpent': budget_spent,
            'budgetUsedPct': budget_used_pct,
            'recentTransactions': recent,
        })


class MonthlyTrendView(APIView):

    def get(self, request):
        db = get_prisma()
        user_id = get_authenticated_user_id(request)
        if not user_id:
            return Response([])

        txs = db.transaction.find_many(
            where={'userId': user_id, 'status': 'completed'},
            order={'date': 'asc'}
        )

        today = local_day(request.user)
        months = {}
        for offset in range(5, -1, -1):
            year, index = divmod(today.year * 12 + today.month - 1 - offset, 12)
            label = datetime(year, index + 1, 1).strftime('%b %Y')
            months[label] = {'month': label, 'income': Decimal(0), 'expense': Decimal(0), 'transfer': Decimal(0)}
        for t in txs:
            key = t.date.strftime('%b %Y')
            if key in months and t.type in ('income', 'expense', 'transfer'):
                months[key][t.type] += t.amount
        data = list(months.values())
        return Response(data)
