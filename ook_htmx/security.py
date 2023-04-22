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
import typing
import inspect
from starlette.requests import HTTPConnection, Request
from urllib.parse import urlencode

_CallableType = typing.TypeVar("_CallableType", bound=typing.Callable)

def has_required_scope(conn: HTTPConnection, scopes: typing.Sequence[str]) -> bool:
    for scope in scopes:
        if scope not in conn.auth.scopes:
            return False
    return True

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

fake_users_db = {
    "johndoe": {
        "username": "johndoe",
        "full_name": "John Doe",
        "email": "johndoe@example.com",
        "hashed_password": "$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW",
        "disabled": False,
    },
    "alice": {
        "username": "alice",
        "full_name": "Alice Wonderson",
        "email": "alice@example.com",
        "hashed_password": "$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW",
        "disabled": True,
    },
}

def verify_password(plain_password, hashed_password):
    '''
    Verify password against hashed password
    '''
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    '''
    Hash password so hash can be stored
    '''
    return pwd_context.hash(password)

def verify_user(username, plain_password):

    userdata = fake_users_db.get(username, None)

    if userdata is not None:
        if verify_password(plain_password, userdata["hashed_password"]):
            return username

    return None

def make_session_id():
    return secrets.token_urlsafe(64)

#
# Adapted from Starlette https://github.com/encode/starlette/blob/master/starlette/authentication.py
# to also take a hxredirect parameter

def requires(scopes, status_code = 403, redirect = None, hxredirect = None):
    scopes_list = [scopes] if isinstance(scopes, str) else list(scopes)

# def requires(
#     scopes: typing.Union[str, typing.Sequence[str]],
#     status_code: int = 403,
#     redirect: typing.Optional[str] = None,
#     hxredirect: typing.Optional[str] = None,
# ) -> typing.Callable[[_CallableType], _CallableType]:
#     scopes_list = [scopes] if isinstance(scopes, str) else list(scopes)

    def decorator(func):
    # def decorator(func: typing.Callable) -> typing.Callable:
        sig = inspect.signature(func)

        for idx, parameter in enumerate(sig.parameters.values()):
            if parameter.name == "request" or parameter.name == "websocket":
                type_ = parameter.name
                break
        else:
            raise Exception(
                f'No "request" or "websocket" argument on function "{func}"'
            )

        # if type_ == "websocket":
        #     # Handle websocket functions. (Always async)
        #     @functools.wraps(func)
        #     async def websocket_wrapper(
        #         *args: typing.Any, **kwargs: typing.Any
        #     ) -> None:
        #         websocket = kwargs.get(
        #             "websocket", args[idx] if idx < len(args) else None
        #         )
        #         assert isinstance(websocket, WebSocket)

        #         if not has_required_scope(websocket, scopes_list):
        #             await websocket.close()
        #         else:
        #             await func(*args, **kwargs)

        #     return websocket_wrapper

        if is_async_callable(func):
            # Handle async request/response functions.
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
            # async def async_wrapper(
            #     *args: typing.Any, **kwargs: typing.Any
            # ) -> Response:
                request = kwargs.get("request", args[idx] if idx < len(args) else None)
                assert isinstance(request, Request)

                if not has_required_scope(request, scopes_list):
                    if hxredirect is not None:
                        print('in nx redirect async')
                        if 'hx-request' in request.headers and request.headers['hx-request']=='true':
                            url = str(request.url_for(hxredirect))
                            response = Response()
                            response.headers['HX-Redirect'] = url
                            return response
                    if redirect is not None:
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
            #def sync_wrapper(*args: typing.Any, **kwargs: typing.Any) -> Response:
                request = kwargs.get("request", args[idx] if idx < len(args) else None)
                assert isinstance(request, Request)

                if not has_required_scope(request, scopes_list):
                    if hxredirect is not None:
                        url = str(request.url_for(hxredirect))
                        response = Response()
                        response.headers['HX-Redirect'] = url
                        return response
                    if redirect is not None:
                        orig_request_qparam = urlencode({"next": str(request.url)})
                        next_url = "{redirect_path}?{orig_request}".format(
                            redirect_path=request.url_for(redirect),
                            orig_request=orig_request_qparam,
                        )
                        return RedirectResponse(url=next_url, status_code=303)
                    raise HTTPException(status_code=status_code)
                return func(*args, **kwargs)

            return sync_wrapper

    return decorator  # type: ignore[return-value]


class CookieAuthBackend(AuthenticationBackend):
    '''
    Check session id in app.state.allowed
    '''

    async def authenticate(self, conn):
        print(conn.cookies)
        try:
            sessionid = conn.cookies['ook_token']
            user = conn.app.state.allowed.get(sessionid, None)
            if user is not None:
                return AuthCredentials(["authenticated"]), SimpleUser(user)

        except KeyError:
            pass


        return None
