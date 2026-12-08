import base64
import binascii
import hashlib
import hmac
import os
import threading
import time
from fastapi import Request
from ..config import settings
from ..core.auth import verify_user
# Session storage lives in core so the CLI can manage sessions too
from ..core.sessions import create_session, delete_session, session_user

# The cookie holds only the random session id
COOKIE_NAME = "ook_session"

def current_user(request: Request) -> str:
    '''
    Dependency: the logged in user (sync so the DB read runs off the event loop)
    '''
    return session_user(request.app.state.G, request.cookies.get(COOKIE_NAME))

def set_session_cookie(response, session_id: str):
    response.set_cookie(
        key=COOKIE_NAME,
        value=session_id,
        max_age=60*settings.max_session_minutes,
        httponly=True,
        samesite="lax",
        secure=settings.ssl_enabled,
    )

def clear_session_cookie(response):
    response.delete_cookie(key=COOKIE_NAME, httponly=True, samesite="lax",
                           secure=settings.ssl_enabled)

def safe_next(next: str) -> str:
    '''
    Only allow redirects to paths on this site (prevents open redirects)
    '''
    if next.startswith('/') and not next.startswith('//') and '\\' not in next:
        return next
    return '/'

#
# HTTP Basic authentication, used by WebDAV clients
#
# Clients send the credentials with every request and bcrypt is deliberately slow,
# so a successful check is remembered for a few minutes. The cache key is an HMAC
# (with a per-process secret) of the credentials and the user's stored password
# hash, so changing a password invalidates it at once. Disabled users are refused
# on every request.
#
BASIC_AUTH_CACHE_SECONDS = 300
_basic_auth_secret = os.urandom(32)
_basic_auth_cache = {}    # key -> expiry (time.monotonic)
_basic_auth_lock = threading.Lock()

def basic_auth_user(G, authorization: str | None) -> str | None:
    '''
    The username for a valid HTTP Basic Authorization header value, otherwise None
    '''
    if not authorization:
        return None
    try:
        scheme, credentials = authorization.split(None, 1)
        if scheme.lower() != 'basic':
            return None
        username, separator, password = base64.b64decode(credentials, validate=True).decode('utf-8').partition(':')
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return None
    if not separator:
        return None

    user = G.getUser(username)
    if user is None or user.get('disabled', False):
        return None

    key = hmac.new(_basic_auth_secret, '\0'.join([username, password, user['hashedpass']]).encode('utf-8'),
                   hashlib.sha256).digest()
    now = time.monotonic()
    with _basic_auth_lock:
        if _basic_auth_cache.get(key, 0) > now:
            return username

    if verify_user(username, password, G) is None:
        return None

    with _basic_auth_lock:
        for stale in [k for k, expiry in _basic_auth_cache.items() if expiry <= now]:
            del _basic_auth_cache[stale]
        _basic_auth_cache[key] = now + BASIC_AUTH_CACHE_SECONDS
    return username
