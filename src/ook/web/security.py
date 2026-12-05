import secrets
from datetime import datetime
from fastapi import Request
from loguru import logger
from ..config import settings
from ..core.auth import verify_user


class RequiresLogin(Exception):
    pass


def make_session_id() -> str:
    '''
    Make a URL safe random session ID
    '''
    return secrets.token_urlsafe(64)

async def current_user(request: Request):
    session_authorization = request.cookies.get("ook_token")
    session_id = request.session.get("session_id")
    token_exp = request.session.get("token_expiry")

    if not session_authorization and not session_id:
        logger.info("No Ook token or Session ID")
        raise RequiresLogin("You must be logged in")
    
    if session_authorization != session_id:
        logger.info("Ook token does not match Session ID")
        raise RequiresLogin("You must be logged in")
    
    if is_token_expired(token_exp):
        logger.info("Access_token is expired")
        raise RequiresLogin("Log in expired")
    
    logger.debug("Valid Session, Access granted.")
    user_id = request.session.get("user_id")
    
    return user_id

def is_token_expired(timestamp: int) -> bool:
    if timestamp:
        # TODO should store timestamp in session not cookie where it can be tampered with
        datetime_from_cookie = datetime.fromtimestamp(timestamp)
        current_time = datetime.now()
        difference_in_minutes = (current_time - datetime_from_cookie).total_seconds() / 60
        return difference_in_minutes >= settings.MAX_SESSION_MINUTES
    else:
        return True



