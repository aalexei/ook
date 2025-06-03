from starlette.authentication import (
    AuthCredentials,
    AuthenticationBackend,
    AuthenticationError,
    SimpleUser,
)
from passlib.context import CryptContext
import secrets
from starlette._utils import is_async_callable
from starlette.responses import RedirectResponse, Response
import functools
import inspect
from starlette.requests import HTTPConnection, Request
from starlette.authentication import has_required_scope
from urllib.parse import urlencode
import base64
import binascii
import logging

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def verifyPassword(plain_password, hashed_password):
    """
    Verify password against hashed password.
    """
    return pwd_context.verify(plain_password, hashed_password)

def getPasswordHash(password):
    """
    Hash password so hash can be stored.
    """
    return pwd_context.hash(password)


def verifyUser(username, plain_password, G):
    """
    Verify password of user in G.
    """
    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                   email=username).one

    if user is not None:
        if verifyPassword(plain_password, user["hashedpass"]):
            return username
        else:
            logging.warning("Incorrect password for username '%s'", username)

    else:
        logging.warning("Unknown username '%s'", username)

    return None


def make_session_id():
    return secrets.token_urlsafe(64)

# Adapted from Starlette
# https://github.com/encode/starlette/blob/master/starlette/authentication.py
# to also take a hxredirect parameter

def requires(scopes, status_code = 403, redirect = None, hxredirect = None):
    scopes_list = [scopes] if isinstance(scopes, str) else list(scopes)

    def decorator(func):
        sig = inspect.signature(func)

        for idx, parameter in enumerate(sig.parameters.values()):
            if parameter.name == "request" or parameter.name == "websocket":
                type_ = parameter.name
                break
        else:
            raise Exception(
                f'No "request" or "websocket" argument on function "{func}"'
            )

        if is_async_callable(func):
            # Handle async request/response functions.
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                request = kwargs.get("request", args[idx] if idx < len(args) else None)
                assert isinstance(request, Request)

                if not has_required_scope(request, scopes_list):
                    if redirect is not None:
                        if 'hx-request' in request.headers and request.headers['hx-request']=='true':
                            response = Response()
                            response.headers['HX-Redirect'] = str(request.url_for(redirect))
                            return response
                        else:
                            orig_request_qparam = urlencode({"next": str(request.url)})
                            next_url = "{redirect_path}?{orig_request}".format(
                                redirect_path=request.url_for(redirect),
                                orig_request=orig_request_qparam,
                            )
                            return RedirectResponse(url=next_url, status_code=303)
                    raise HTTPException(status_code=status_code)
                return await func(*args, **kwargs)

            return async_wrapper

        else:
            # Handle sync request/response functions.
            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                request = kwargs.get("request", args[idx] if idx < len(args) else None)
                assert isinstance(request, Request)

                if not has_required_scope(request, scopes_list):
                    if redirect is not None:
                        if 'hx-request' in request.headers and request.headers['hx-request']=='true':
                            response = Response()
                            response.headers['HX-Redirect'] = str(request.url_for(redirect))
                            return response
                        else:
                            orig_request_qparam = urlencode({"next": str(request.url)})
                            next_url = "{redirect_path}?{orig_request}".format(
                                redirect_path=request.url_for(redirect),
                                orig_request=orig_request_qparam,
                            )
                            return RedirectResponse(url=next_url, status_code=303)
                    raise HTTPException(status_code=status_code)
                return func(*args, **kwargs)

            return sync_wrapper

    return decorator


class CookieAuthBackend(AuthenticationBackend):
    """Check session id in app.state.allowed."""

    async def authenticate(self, conn):
        try:
            sessionid = conn.cookies['ook_token']
            user = conn.app.state.allowed.get(sessionid, None)
            if user is not None:
                return AuthCredentials(["authenticated"]), SimpleUser(user)

        except KeyError:
            pass

        return None

class BasicAuthBackend(AuthenticationBackend):
    '''
    Used by Webdav over SSL
    '''
    async def authenticate(self, conn):
        if "Authorization" not in conn.headers:
            print("Authorization not in headers")
            return

        auth = conn.headers["Authorization"]
        try:
            scheme, credentials = auth.split()
            if scheme.lower() != 'basic':
                return
            decoded = base64.b64decode(credentials).decode("ascii")
        except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
            raise AuthenticationError('Invalid basic auth credentials')

        username, _, password = decoded.partition(":")

        if verifyUser(username, password, conn.app.state.G) is not None:
            return AuthCredentials(["authenticated"]), SimpleUser(username)
        else:
            return None
