# {{{ Imports
import time
import sys
import re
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
import util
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
def home(request: Request,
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

@app.get("/search", response_class=HTMLResponse)
def search(request: Request,
              G: ookgraph_dependency,
              username: str = Depends(security.current_user),
              q: str | None = None,
               ):

    error = ""

    # Default search
    if q is None or len(q.strip())==0:
        q = 'so:created ki:Document'

    so = re.search(r'so:(\w+)', q)
    if so:
        order = so.group(1)
        q = re.sub(r'so:(\w+)', '', q)
        sortq = 'so:'+order
    else:
        order = 'year'
        sortq = ''

    orders = {
        'year':'json_extract(n.data,"$.date[0]") DESC',
        'ryear':'json_extract(n.data,"$.date[0]") ASC',
        'created':'n.data.ctime DESC',
        'rcreated':'n.data.ctime ASC',
        'modified':'n.data.mtime DESC',
        'rmodified':'n.data.mtime ASC',
        'rating':'n.data.rating DESC',
        'rrating':'n.data.rating ASC',
    }

    so = re.search(r'ra:(\d+)', q)
    if so:
        rating = so.group(1)
        q = re.sub(r'ra:(\d+)', '', q)
        ratingq = 'ra:'+rating
    else:
        rating = ''
        ratingq = ''

    q = q.strip()
        
    try:
        ORDER = orders[order]

        if len(q.strip())==0:
            nodes = G.fetch("(n)", ORDER=ORDER, LIMIT=50)
            # nodes = G.fetch("(n)", ORDER=ORDER)
        else:
            nodes = G.fetch("(n)", n_fts=q, ORDER=ORDER, LIMIT=50)
            # nodes = G.fetch("(n)", n_fts=query, ORDER=ORDER)
    except Exception as x:
        logger.error(x)
        error = str(x)
        nodes = []

    if len(rating)>0:
        nodes = [n for n in nodes if str(n.get('rating',0)) in rating]
    # limit in python so rating filter works (rating not always present)
    nodes = nodes[:50]
    # TODO also remove Space and User kinds

    for n in nodes:
        util.enhanceItem(n)
    
    query = f'{sortq} {ratingq} {q} '
    
    return templates.TemplateResponse("search.html",
                                      {"request": request,
                                       "username": username,
                                       "graphname": G.dbname,
                                       "items": nodes,
                                       "error": error,
                                       "q": query,
                                       })

@app.get("/space", response_class=HTMLResponse)
def space(request: Request,
              G: ookgraph_dependency,
              username: str = Depends(security.current_user),
               ):
    return templates.TemplateResponse("space.html",
                                      {"request": request,
                                       "username": username,
                                       "graphname": G.dbname,
                                       })


@app.get("/node/{uid}", response_class=HTMLResponse)
def node(request: Request,
              G: ookgraph_dependency,
              uid: str,
              username: str = Depends(security.current_user),
               ):
    
    try:
        node = G.getuid(uid)
        kind = node['kind']
        util.enhanceItem(node)
        tamplatename = f"node_{kind}.html".lower()
        template = templates.get_template(tamplatename)
    except Exception as x:
        logger.error(x)
        template=templates.get_template("node_other.html")

    return template.render({"request": request,
                            "username": username,
                            "graphname": G.dbname,
                            "node": node,
                            })
    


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
