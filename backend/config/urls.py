"""config URL Configuration"""
from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from apps.categories.views import (
    PaymentMethodListCreateView, PaymentMethodDetailView,
    IncomeSourceListCreateView, IncomeSourceDetailView
)

def health_check(request):
    try:
        from utils.prisma_client import get_prisma
        get_prisma().query_raw("SELECT 1")
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "healthy"})


api_urlpatterns = [
    path('auth/', include('apps.authentication.urls')),
    path('transactions/', include('apps.transactions.urls')),
    path('categories/', include('apps.categories.urls')),
    path('payment-methods/', PaymentMethodListCreateView.as_view(), name='payment-methods'),
    path('payment-methods/<str:pk>/', PaymentMethodDetailView.as_view(), name='payment-methods-detail'),
    path('income-sources/', IncomeSourceListCreateView.as_view(), name='income-sources'),
    path('income-sources/<str:pk>/', IncomeSourceDetailView.as_view(), name='income-sources-detail'),
    path('budgets/', include('apps.budgets.urls')),
    path('analytics/', include('apps.analytics.urls')),
    path('reports/', include('apps.reports.urls')),
    path('notifications/', include('apps.notifications.urls')),
    path('audit-logs/', include('apps.audit.urls')),
]

urlpatterns = [
    path('', health_check, name='health-check'),
    path('health/', health_check, name='health-check-alt'),
    path('admin/', admin.site.urls),
    # Support both /api/... and direct /... without /api prefix
    path('api/', include(api_urlpatterns)),
    path('', include(api_urlpatterns)),
]
