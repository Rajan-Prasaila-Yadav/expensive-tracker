from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    RegisterView, LoginView, ProfileView, SettingsView, ChangePasswordView, ActiveSessionsView,
)

urlpatterns = [
    path('register/', RegisterView.as_view(), name='auth-register'),
    path('login/', LoginView.as_view(), name='auth-login'),
    path('refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('profile/', ProfileView.as_view(), name='auth-profile'),
    path('settings/', SettingsView.as_view(), name='auth-settings'),
    path('change-password/', ChangePasswordView.as_view(), name='auth-change-password'),
    path('sessions/', ActiveSessionsView.as_view(), name='auth-sessions'),
]
