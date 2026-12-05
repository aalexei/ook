import hashlib
import secrets
import threading
import time
import logging
from ..config import settings
from .exceptions import UnauthorizedException

#
# Server-side sessions
#
# A session is identified by a random id (held by the client, e.g. in a cookie).
# Valid sessions are kept in the graph's settings table under SESSIONS_KEY as
#   {sha256(session_id): {'user':..., 'created':..., 'expires':...}}
# Only the hash is stored so a copy of the database can't be used to log in.
#
SESSIONS_KEY = "sessions"

# Serialise read-modify-write of the sessions setting between threads
_lock = threading.Lock()

def _hash(session_id: str) -> str:
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()

def load_sessions(G) -> dict:
    try:
        return G.getsetting(SESSIONS_KEY)
    except KeyError:
        return {}

def create_session(G, username: str) -> str:
    '''
    Record a new session for username, pruning expired ones. Return the session id.
    '''
    session_id = secrets.token_urlsafe(32)
    now = time.time()
    with _lock, G.connection:
        sessions = {k:v for k,v in load_sessions(G).items() if v['expires'] > now}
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
        sessions = load_sessions(G)
        if sessions.pop(_hash(session_id), None) is not None:
            G.savesetting(SESSIONS_KEY, sessions)

def delete_user_sessions(G, username: str) -> int:
    '''
    Remove all sessions for username (password change, user deleted). Return number removed.
    '''
    with _lock, G.connection:
        sessions = load_sessions(G)
        keep = {k:v for k,v in sessions.items() if v['user'] != username}
        removed = len(sessions) - len(keep)
        if removed:
            G.savesetting(SESSIONS_KEY, keep)
    return removed

def session_user(G, session_id: str | None) -> str:
    '''
    Return the user for a valid, unexpired session, otherwise raise UnauthorizedException
    '''
    if not session_id:
        logging.info("No session id")
        raise UnauthorizedException("You must be logged in")

    session = load_sessions(G).get(_hash(session_id))
    if session is None:
        logging.info("Unknown session")
        raise UnauthorizedException("You must be logged in")

    if session['expires'] <= time.time():
        logging.info("Session expired")
        delete_session(G, session_id)
        raise UnauthorizedException("Log in expired")

    return session['user']
