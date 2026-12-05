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
