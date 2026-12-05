import hashlib
import secrets
import threading
import time
from fastapi import Request
from loguru import logger
from ..config import settings
from ..core.auth import verify_user
from ..core.exceptions import UnauthorizedException

#
# Server-side sessions
#
# The cookie holds only a random session id. Valid sessions are kept in the
# graph's settings table under SESSIONS_KEY as
#   {sha256(session_id): {'user':..., 'created':..., 'expires':...}}
# Only the hash is stored so a copy of the database can't be used to log in.
#
COOKIE_NAME = "ook_session"
SESSIONS_KEY = "sessions"

# Serialise read-modify-write of the sessions setting between request threads
_lock = threading.Lock()

def _hash(session_id: str) -> str:
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()

def _load_sessions(G) -> dict:
    try:
        return G.getsetting(SESSIONS_KEY)
    except KeyError:
        return {}

def create_session(G, username: str) -> str:
    '''
    Record a new session for username, pruning expired ones. Return the session id for the cookie.
    '''
    session_id = secrets.token_urlsafe(32)
    now = time.time()
    with _lock, G.connection:
        sessions = {k:v for k,v in _load_sessions(G).items() if v['expires'] > now}
        sessions[_hash(session_id)] = {
            'user': username,
            'created': now,
            'expires': now + 60*settings.max_session_minutes,
        }
        G.savesetting(SESSIONS_KEY, sessions)
    return session_id

def delete_session(G, session_id: str | None):
    '''
    Remove a session (logout or expiry)
    '''
    if not session_id:
        return
    with _lock, G.connection:
        sessions = _load_sessions(G)
        if sessions.pop(_hash(session_id), None) is not None:
            G.savesetting(SESSIONS_KEY, sessions)

def session_user(G, session_id: str | None) -> str:
    '''
    Return the user for a valid, unexpired session, otherwise raise UnauthorizedException
    '''
    if not session_id:
        logger.info("No session cookie")
        raise UnauthorizedException("You must be logged in")

    session = _load_sessions(G).get(_hash(session_id))
    if session is None:
        logger.info("Unknown session")
        raise UnauthorizedException("You must be logged in")

    if session['expires'] <= time.time():
        logger.info("Session expired")
        delete_session(G, session_id)
        raise UnauthorizedException("Log in expired")

    return session['user']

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
