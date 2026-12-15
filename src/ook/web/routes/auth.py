from typing import Annotated
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from loguru import logger
from .. import security
from ..deps import Graph
from ..templating import templates

router = APIRouter()

@router.get("/login", response_class=HTMLResponse)
async def login_get(request: Request,
                    next: str = "",
                    error: str|None = None):
    '''
    Present a login form
    '''
    logger.debug(f"Login with next: '{next}'")
    context = {"next":next}
    if error is not None:
        context['error'] = error
    return templates.TemplateResponse(request=request, name="login.html", context=context)

@router.post("/login")
def login_post(request: Request,
               G: Graph,
               username: Annotated[str, Form()],
               password: Annotated[str, Form()],
               # empty when the login page was opened directly (e.g. after logout)
               next: Annotated[str, Form()] = ""):
    '''
    Check login credentials
    '''
    logger.debug(f"Login by {username}")

    if security.verify_user(username, password, G):
        #
        # Authenticated correctly, set session cookie
        #
        # Replace any existing session from this browser
        security.delete_session(G, request.cookies.get(security.COOKIE_NAME))
        session_id = security.create_session(G, username)

        next = security.safe_next(next)
        response = RedirectResponse(next, status_code=303)
        security.set_session_cookie(response, session_id)
        logger.debug(f"Redirecting to {next}")
        return response
    else:
        #
        # Return login form
        #
        return templates.TemplateResponse(request=request, name="login.html",
                                          context={"error":"Incorrect Login", "next":next})

@router.get("/logout")
def logout(request: Request, G: Graph):
    security.delete_session(G, request.cookies.get(security.COOKIE_NAME))
    response = RedirectResponse("/login", status_code=303)
    security.clear_session_cookie(response)
    return response
