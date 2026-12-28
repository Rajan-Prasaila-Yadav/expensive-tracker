import csv
from io import StringIO
from datetime import datetime
from django.http import HttpResponse
from rest_framework.views import APIView
from rest_framework.response import Response
from utils.prisma_client import get_prisma
from utils.auth_helper import get_authenticated_user_id

def safe_text(value):
    return "'" + value if value and value.lstrip().startswith(("=", "+", "-", "@")) else value


class ReportExportCSVView(APIView):

    def get(self, request):
        db = get_prisma()
        user_id = get_authenticated_user_id(request)
        if not user_id:
            return Response({"error": "User required"}, status=401)

        txs = db.transaction.find_many(
            where={'userId': user_id},
            order={'date': 'desc'},
            include={'category': True, 'paymentMethod': True}
        )

        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="transactions_export_{datetime.now().strftime("%Y%m%d")}.csv"'

        # UTF-8 BOM for Excel compatibility
        response.write('\ufeff')

        writer = csv.writer(response)
        writer.writerow(['Date', 'Time', 'Title', 'Type', 'Category', 'Payment Method', 'Status', 'Amount', 'Net contribution', 'Notes'])

        for t in txs:
            cat_name = t.category.name if t.category else ''
            pm_name = t.paymentMethod.name if t.paymentMethod else ''
            amt = t.amount if t.type == 'income' else -t.amount
            writer.writerow([
                t.date.strftime('%Y-%m-%d'),
                t.time,
                safe_text(t.title),
                t.type.upper(),
                safe_text(cat_name),
                safe_text(pm_name),
                t.status.upper(),
                amt,
                amt if t.status == "completed" and t.type in ("income", "expense") else 0,
                safe_text(t.notes or ''),
            ])

        return response
