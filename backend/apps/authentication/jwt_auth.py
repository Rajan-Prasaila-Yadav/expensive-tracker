"""Custom JWT Authentication for Prisma UUID users in Django REST Framework."""
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import AccessToken
from utils.prisma_client import get_prisma

class PrismaAuthUser:
    """Lightweight user class for Django request.user."""
    def __init__(self, user_data):
        self.id = user_data.id if hasattr(user_data, 'id') else user_data.get('id')
        self.name = user_data.name if hasattr(user_data, 'name') else user_data.get('name')
        self.email = user_data.email if hasattr(user_data, 'email') else user_data.get('email')
        self.timezone = getattr(user_data, "timezone", "UTC")
        self.is_authenticated = True
        self.is_anonymous = False
        self.is_active = True

    def __str__(self):
        return f"{self.email} ({self.id})"


class PrismaJWTAuthentication(BaseAuthentication):
    """Authenticate requests using JWT tokens with Prisma UUID user IDs."""
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        from rest_framework_simplejwt.exceptions import TokenError
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AuthenticationFailed("Invalid authorization header.")
        try:
            token = AccessToken(parts[1])
        except TokenError as exc:
            raise AuthenticationFailed("Sign in again.") from exc
        uid, sid = token.get("user_id"), token.get("sid")
        if not uid or not sid:
            raise AuthenticationFailed("Sign in again.")
        device = get_prisma().device.find_first(
            where={"id": sid, "userId": uid}, include={"user": True}
        )
        if not device or not device.user:
            raise AuthenticationFailed("Session has ended.")
        return PrismaAuthUser(device.user), token
