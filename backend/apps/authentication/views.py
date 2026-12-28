import json
import os
import secrets
import urllib.error
import urllib.request
import bcrypt
from datetime import datetime
from prisma.errors import UniqueViolationError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from utils.prisma_client import get_prisma
from utils.auth_helper import get_authenticated_user_id

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(10)
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def check_password(password: str, hashed: str) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))
    except Exception:
        return False

def generate_tokens_for_user(user_id, request, previous=None):
    # One row per session. Atomically replacing its identifier consumes the
    # previous refresh token and invalidates the corresponding access token.
    from uuid import uuid4
    from django.utils import timezone
    from rest_framework.exceptions import AuthenticationFailed
    sid = str(uuid4())
    db = get_prisma()
    if previous:
        changed = db.device.update_many(
            where={'userId': user_id, 'id': previous},
            data={'id': sid, 'lastActive': timezone.now()}
        )
        if changed != 1:
            raise AuthenticationFailed('Session has ended.')
    else:
        device, browser = parse_user_agent(request.META.get('HTTP_USER_AGENT', ''))
        db.device.create(data={'id': sid, 'userId': user_id, 'name': device,
                               'os': device, 'browser': browser})
    refresh = RefreshToken()
    refresh['user_id'] = user_id
    refresh['sid'] = sid
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


class SessionRefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        from rest_framework_simplejwt.exceptions import TokenError
        from rest_framework.exceptions import AuthenticationFailed
        value = request.data.get('refresh')
        if not isinstance(value, str) or not value:
            raise AuthenticationFailed('Missing refresh token.')
        try:
            token = RefreshToken(value)
        except TokenError as exc:
            raise AuthenticationFailed('Invalid refresh token.') from exc
        if not token.get('sid') or not token.get('user_id'):
            raise AuthenticationFailed('Sign in again.')
        return Response(generate_tokens_for_user(token['user_id'], request, token['sid']))


def parse_user_agent(ua_string: str):
    """Simple parser for user agent to detect device, browser, OS."""
    ua = ua_string.lower()
    device = "Desktop"
    os_name = "Windows"
    browser = "Chrome"

    if "mobile" in ua or "android" in ua or "iphone" in ua:
        device = "Mobile Phone"
        if "iphone" in ua: os_name = "iOS"
        elif "android" in ua: os_name = "Android"
    elif "ipad" in ua or "tablet" in ua:
        device = "Tablet"
        os_name = "iPadOS"
    elif "macintosh" in ua or "mac os" in ua:
        os_name = "macOS"
    elif "linux" in ua:
        os_name = "Linux"

    if "firefox" in ua: browser = "Firefox"
    elif "safari" in ua and "chrome" not in ua: browser = "Safari"
    elif "edg" in ua: browser = "Edge"
    elif "opera" in ua or "opr" in ua: browser = "Opera"

    return f"{os_name} {device}", browser


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        name = data.get('name', '').strip() or 'User'
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if not email or not password:
            return Response(
                {"error": "Email and password are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(password.encode('utf-8')) > 72:
            return Response({'error': 'Password exceeds 72 bytes.'}, status=400)
        if len(password) < 6:
            return Response(
                {"error": "Password must be at least 6 characters."},
                status=status.HTTP_400_BAD_REQUEST
            )

        db = get_prisma()
        existing = db.user.find_unique(where={'email': email})
        pw_hash = hash_password(password)

        if existing:
            return Response({"error": "An account with this email already exists. Please sign in."}, status=status.HTTP_409_CONFLICT)
        else:
            user = db.user.create(
                data={
                    'name': name,
                    'email': email,
                    'passwordHash': pw_hash,
                    'currency': 'INR',
                    'timezone': 'Asia/Kolkata',
                    'language': 'en',
                }
            )
            try:
                db.usersettings.create(data={'userId': user.id})
            except Exception:
                pass

        tokens = generate_tokens_for_user(user.id, request)

        return Response({
            'user': {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'currency': user.currency,
                'avatar': user.avatar,
            },
            'tokens': tokens,
            'message': 'Account registered successfully in database.'
        }, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if not email or not password:
            return Response(
                {"error": "Email and password are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        db = get_prisma()
        user = db.user.find_unique(where={'email': email})
        if not user:
            return Response({"error": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        if not check_password(password, user.passwordHash):
            return Response(
                {"error": "Invalid email or password."},
                status=status.HTTP_401_UNAUTHORIZED
            )

        tokens = generate_tokens_for_user(user.id, request)

        # Record audit log for login
        try:
            ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
            ua = request.META.get('HTTP_USER_AGENT', 'Chrome on Windows')
            device, browser = parse_user_agent(ua)
            db.auditlog.create(
                data={
                    'userId': user.id,
                    'action': 'USER_LOGIN',
                    'entity': 'UserSession',
                    'entityId': user.id,
                    'ip': ip,
                    'device': device,
                    'browser': browser,
                    'result': 'success',
                }
            )
        except Exception:
            pass

        return Response({
            'user': {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'phone': user.phone,
                'avatar': user.avatar,
                'currency': user.currency,
                'timezone': user.timezone,
                'language': user.language,
                'joinedAt': user.createdAt.strftime('%Y-%m-%d'),
            },
            'tokens': tokens,
            'message': 'Login successful.'
        })


class GoogleAuthView(APIView):
    """Exchanges a verified Supabase Google OAuth access token for app JWT session tokens."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        access_token = request.data.get('accessToken') or request.data.get('access_token')
        if not isinstance(access_token, str) or not access_token.strip():
            return Response(
                {"error": "Missing Supabase access token."},
                status=status.HTTP_400_BAD_REQUEST
            )

        supabase_url = os.getenv('SUPABASE_URL', '').rstrip('/')
        supabase_key = os.getenv('SUPABASE_ANON_KEY', '')
        if not supabase_url or not supabase_key:
            return Response(
                {"error": "Google sign-in is not configured on the server."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )

        # Verify the access token directly with Supabase Auth
        req = urllib.request.Request(
            f"{supabase_url}/auth/v1/user",
            headers={
                'Authorization': f"Bearer {access_token.strip()}",
                'apikey': supabase_key,
                'Accept': 'application/json',
            },
            method='GET',
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                sb_user = json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError:
            return Response(
                {"error": "Invalid or expired Google sign-in session. Please try again."},
                status=status.HTTP_401_UNAUTHORIZED
            )
        except Exception:
            return Response(
                {"error": "Could not verify Google sign-in with Supabase. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY
            )

        email = (sb_user.get('email') or '').strip().lower()
        if not email:
            return Response(
                {"error": "Google account did not provide an email address."},
                status=status.HTTP_400_BAD_REQUEST
            )

        meta = sb_user.get('user_metadata') or {}
        if not sb_user.get('email_confirmed_at') and not meta.get('email_verified'):
            return Response(
                {"error": "Google account email is not verified."},
                status=status.HTTP_401_UNAUTHORIZED
            )

        name = (meta.get('full_name') or meta.get('name') or email.split('@')[0]).strip() or 'Google User'
        avatar = (meta.get('avatar_url') or meta.get('picture') or '').strip()

        db = get_prisma()
        user = db.user.find_unique(where={'email': email})

        if not user:
            try:
                user = db.user.create(
                    data={
                        'name': name,
                        'email': email,
                        'avatar': avatar or None,
                        'passwordHash': hash_password(secrets.token_urlsafe(32)),
                        'currency': 'INR',
                        'timezone': 'Asia/Kolkata',
                        'language': 'en',
                    }
                )
                try:
                    db.usersettings.create(data={'userId': user.id})
                except Exception:
                    pass
            except UniqueViolationError:
                user = db.user.find_unique(where={'email': email})
                if not user:
                    return Response(
                        {"error": "Could not load account after creation. Please try again."},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )
        else:
            update_data = {}
            if avatar and not user.avatar:
                update_data['avatar'] = avatar
            if name and user.name in ('User', 'Google User'):
                update_data['name'] = name
            if update_data:
                try:
                    user = db.user.update(where={'id': user.id}, data=update_data)
                except Exception:
                    pass

        tokens = generate_tokens_for_user(user.id, request)

        try:
            ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
            ua = request.META.get('HTTP_USER_AGENT', 'Chrome on Windows')
            device, browser = parse_user_agent(ua)
            db.auditlog.create(
                data={
                    'userId': user.id,
                    'action': 'GOOGLE_OAUTH_LOGIN',
                    'entity': 'UserSession',
                    'entityId': user.id,
                    'ip': ip,
                    'device': device,
                    'browser': browser,
                    'result': 'success',
                }
            )
        except Exception:
            pass

        joined_at = user.createdAt.strftime('%Y-%m-%d') if getattr(user, 'createdAt', None) else datetime.now().strftime('%Y-%m-%d')

        return Response({
            'user': {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'phone': getattr(user, 'phone', None),
                'avatar': user.avatar,
                'currency': getattr(user, 'currency', 'INR'),
                'timezone': getattr(user, 'timezone', 'Asia/Kolkata'),
                'language': getattr(user, 'language', 'en'),
                'joinedAt': joined_at,
            },
            'tokens': tokens,
            'message': 'Google Sign-In successful.'
        }, status=status.HTTP_200_OK)


class ProfileView(APIView):

    def get(self, request):
        user_id = get_authenticated_user_id(request)
        db = get_prisma()

        if not user_id:
            return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)
        user = db.user.find_unique(where={'id': user_id})

        if not user:
            return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        settings = db.usersettings.find_unique(where={'userId': user.id})

        return Response({
            'id': user.id,
            'name': user.name,
            'email': user.email,
            'phone': user.phone,
            'avatar': user.avatar,
            'currency': user.currency,
            'timezone': user.timezone,
            'language': user.language,
            'dateFormat': user.dateFormat,
            'joinedAt': user.createdAt.strftime('%Y-%m-%d'),
            'settings': {
                'budgetAlerts': settings.budgetAlerts if settings else True,
                'transactionAlerts': settings.transactionAlerts if settings else True,
                'weeklyReport': settings.weeklyReport if settings else True,
                'monthlyReport': settings.monthlyReport if settings else False,
                'securityAlerts': settings.securityAlerts if settings else True,
                'emailDigest': settings.emailDigest if settings else False,
                'compactMode': settings.compactMode if settings else False,
                'showBalance': settings.showBalance if settings else True,
                'animations': settings.animations if settings else True,
                'theme': settings.theme if settings else "system",
            } if settings else {}
        })

    def put(self, request):
        user_id = get_authenticated_user_id(request)
        db = get_prisma()

        if not user_id:
            return Response({"error": "Authentication required"}, status=status.HTTP_401_UNAUTHORIZED)

        data = request.data
        update_data = {}
        if 'name' in data: update_data['name'] = data['name']
        if 'phone' in data: update_data['phone'] = data['phone']
        if 'currency' in data: update_data['currency'] = data['currency']
        if 'timezone' in data:
            from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
            try:
                ZoneInfo(data['timezone'])
            except (TypeError, ValueError, ZoneInfoNotFoundError):
                return Response({'error': 'Invalid time zone.'}, status=400)
            update_data['timezone'] = data['timezone']
        if 'language' in data: update_data['language'] = data['language']
        if 'dateFormat' in data: update_data['dateFormat'] = data['dateFormat']
        if 'avatar' in data: update_data['avatar'] = data['avatar']

        updated_user = db.user.update(
            where={'id': user_id},
            data=update_data
        )

        return Response({
            'message': 'Profile updated successfully',
            'user': {
                'id': updated_user.id,
                'name': updated_user.name,
                'email': updated_user.email,
                'phone': updated_user.phone,
                'currency': updated_user.currency,
                'language': updated_user.language,
                'timezone': updated_user.timezone,
            }
        })


class SettingsView(APIView):

    def put(self, request):
        user_id = get_authenticated_user_id(request)
        db = get_prisma()
        if not user_id:
            return Response({"error": "Authentication required"}, status=status.HTTP_401_UNAUTHORIZED)

        data = request.data
        settings_data = {
            'budgetAlerts': data.get('budgetAlerts', True),
            'transactionAlerts': data.get('transactionAlerts', True),
            'weeklyReport': data.get('weeklyReport', True),
            'monthlyReport': data.get('monthlyReport', False),
            'securityAlerts': data.get('securityAlerts', True),
            'emailDigest': data.get('emailDigest', False),
            'compactMode': data.get('compactMode', False),
            'showBalance': data.get('showBalance', True),
            'animations': data.get('animations', True),
            'theme': data.get('theme', 'system'),
        }

        settings = db.usersettings.upsert(
            where={'userId': user_id},
            data={
                'create': {'userId': user_id, **settings_data},
                'update': settings_data,
            }
        )

        return Response({'message': 'Settings saved successfully', 'settings': settings_data})


class ChangePasswordView(APIView):

    def post(self, request):
        user_id = get_authenticated_user_id(request)
        db = get_prisma()
        if not user_id:
            return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)
        user = db.user.find_unique(where={'id': user_id})

        d = request.data
        current_pw = d.get('currentPassword', '')
        new_pw = d.get('newPassword', '')

        if len(new_pw.encode('utf-8')) > 72:
            return Response({'error': 'Password exceeds 72 bytes.'}, status=400)
        if not new_pw or len(new_pw) < 6:
            return Response({"error": "New password must be at least 6 characters."}, status=status.HTTP_400_BAD_REQUEST)

        if not current_pw or not check_password(current_pw, user.passwordHash):
            return Response({"error": "Current password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)

        new_hash = hash_password(new_pw)
        with db.tx() as tx:
            tx.user.update(where={'id': user_id}, data={'passwordHash': new_hash})
            tx.device.delete_many(where={'userId': user_id, 'id': {'not': request.auth['sid']}})

        return Response({'message': 'Password changed successfully.'})


class ActiveSessionsView(APIView):
    def get(self, request):
        from django.utils import timezone
        from rest_framework_simplejwt.settings import api_settings
        rows = get_prisma().device.find_many(
            where={'userId': request.user.id,
                   'lastActive': {'gte': timezone.now() - api_settings.REFRESH_TOKEN_LIFETIME}},
            order={'lastActive': 'desc'}
        )
        return Response({'sessions': [{
            'id': row.id, 'device': row.name, 'browser': row.browser,
            'ip': '', 'location': '', 'lastActive': row.lastActive.isoformat(),
            'isCurrent': row.id == request.auth['sid']
        } for row in rows]})

    def post(self, request):
        where = {'userId': request.user.id}
        action = request.data.get('action')
        if action == 'revoke_all_others':
            where['id'] = {'not': request.auth['sid']}
        elif action == 'logout':
            where['id'] = request.auth['sid']
        elif action == 'revoke' and isinstance(request.data.get('sessionId'), str):
            where['id'] = request.data['sessionId']
        else:
            return Response({'error': 'Invalid action'}, status=400)
        count = get_prisma().device.delete_many(where=where)
        if action == 'revoke' and not count:
            return Response({'error': 'Session no longer exists.'}, status=404)
        return Response({'revoked': count})
