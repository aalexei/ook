#!/usr/bin/env python3

from starlette.applications import Starlette
from starlette.config import Config
# from starlette.datastructures import Secret
# from starlette.authentication import requires
from starlette.middleware import Middleware
from starlette.middleware.authentication import AuthenticationMiddleware, AuthenticationError
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import (
    PlainTextResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    )
from starlette.routing import Route
from starlette.templating import Jinja2Templates
import security
from security import requires

templates = Jinja2Templates(directory='templates')
config = Config('.env')



#@requires('authenticated', redirect='login')
async def root(request):

    context = {"request": request,
              }
    return templates.TemplateResponse("root.html", context)


@requires('authenticated', hxredirect='login')
async def test_click(request):

    #print(request.headers)
    response = PlainTextResponse('This is dumb dashboard.')
    #response.headers['HX-Redirect'] = "/"
    return response




@requires('authenticated', redirect='login')
async def dashboard(request):
    return PlainTextResponse('This is dumb dashboard.')


async def login(request):
    '''
    Log in to server
    Sets a cookie with session id and stores the session as allowed
    '''

    async with request.form() as form:
        try:
            #print(form)
            username = form['username']
            password = form['password']
            next_url= form.get('next','/')

            # Verify user
            user = security.verify_user(username, password)
            if user is None:
                raise AuthenticationError

            # Set cookie
            sessionid = security.make_session_id()
            response = RedirectResponse(url=next_url, status_code=303)
            response.set_cookie(
                key='ook_token',
                value=sessionid,
                httponly=True,
                max_age=1800,
                expires=1800,
            )
            request.app.state.allowed[sessionid] = user

            return response

        except (KeyError, AuthenticationError):
            # Get any 'next' parameter and store in form for post-authentication
            context = {"request": request, "next":request.query_params.get("next","/")}
            return templates.TemplateResponse("login.html", context)

async def logout(request):

    response = templates.TemplateResponse("logout.html", context={'request':request})

    if 'ook_token' in  request.cookies:
        sessionid = request.cookies['ook_token']
        if sessionid in request.app.state.allowed:
            del request.app.state.allowed[sessionid]
        response.delete_cookie(key='ook_token')

    return response



routes = [
    Route("/", endpoint=root),
    Route("/dashboard", endpoint=dashboard),
    Route("/login", endpoint=login, methods=["GET","POST"]),
    Route("/logout", endpoint=logout),
    Route("/test/click", endpoint=test_click, methods=["POST"]),
]

middleware = [
    Middleware(AuthenticationMiddleware, backend=security.CookieAuthBackend()),
]

app = Starlette(routes=routes, middleware=middleware)
app.state.allowed={}
