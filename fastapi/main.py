# {{{ Imports
import time
import sys
from urllib.parse import urlparse, quote
from pathlib import Path
import logging
import argparse
from fastapi import FastAPI, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
import uvicorn
from pydantic import BaseModel
from typing import Annotated
from loguru import logger

#
# Fix import path
#
sys.path.insert(0, '..')
from ook_core import ook, eek, files, parsing, bibtex, graphydb, dav
import settings
import security
import log
# }}}

#
# Exceptions
#
async def not_found(request, exc):
    return templates.TemplateResponse("404.html", {"request": request})
    
exceptions = {
    404: not_found,
} 

#
# App
#
app = FastAPI(title=settings.TITLE, version=settings.VERSION, exception_handlers=exceptions)
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")
app.add_middleware(SessionMiddleware, secret_key='some-secret-key')
dbdirpath = Path(settings.OOKPATH).expanduser().resolve()
G = ook.OokGraph(dbdirpath.as_posix())

log.set_logger()

# since we are off by a sub-dir
G.ookeekdir = G.ookeekdir.parent.parent/"eeks"
eek.collectEeks(G.ookeekdir)

def get_ookgraph():
    return G

ookgraph_dependency = Annotated[ook.OokGraph, Depends(get_ookgraph)]


#
# Authentication exception handler
#
@app.exception_handler(security.RequiresLogin)
async def requires_login(request: Request,
                         e: Exception):
    next = quote(request.url.path)
    if len(e.args)>0:
        error = quote(str(e.args[0]))
        logger.debug(f"exception: '{error}'")
    else:
        error = None
    logger.debug(f"next: {next}")
    if error is not None:
        return RedirectResponse(f"/login?next={next}&error={error}")
    else:
        return RedirectResponse(f"/login?next={next}")

#
# End points
#
    
@app.get("/", response_class=HTMLResponse)
def get_items(request: Request,
              G: ookgraph_dependency,
              username: str = Depends(security.current_user),
               ):
    stats = G.stats
    logger.info("Here is an info")
    logger.warning("Here is a warning")
    logger.error("Here is an error")
    logger.debug("Here is a debug message")
    return templates.TemplateResponse("home.html",
                                      {"request": request,
                                       "username": username,
                                       "graphname": G.dbname,
                                       "stats": stats})



@app.get("/login", response_class=HTMLResponse)
async def login_get(request: Request,
                    next: str = "",
                    error: str|None = None):
    '''
    Present a login form
    '''
    logger.debug(f"Login with next: '{next}'")
    params = {"request":request, "next":next}
    if error is not None:
        params['error'] = error
    return templates.TemplateResponse("login.html", params)

@app.post("/login")
async def login_post(request: Request,
                     G: ookgraph_dependency,
                     username: Annotated[str, Form()],
                     password: Annotated[str, Form()],
                     next: Annotated[str, Form()]):
    '''
    Check login credentials
    '''
    logger.debug(f"Login by {username}")

    if security.verify_user(username, password, G):
        #
        # Authenticated correctly, set session cookie
        #
        if len(next)==0:
            next="/"
        response = RedirectResponse(next, status_code=303)
        session_id = request.session["session_id"] = security.make_session_id()
        request.session["token_expiry"] = time.time()
        request.session["user_id"] = username
        response.set_cookie(key="ook_token", value=session_id)
        response.status_code = 303
        logger.debug(f"Redirecting to {next}")
        return response
    else:
        #
        # Return login form
        #
        return templates.TemplateResponse(
            "login.html", {"request":request, "error":"Incorrect Login", "next":next}
        )

@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(key="ook_token")
    return response


#
# Launch server
#
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8888,
        log_config=None, # Use the existing logging
        log_level=None, # Prevent resetting the log level
        reload=True,
    )
