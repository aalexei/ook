import time
import sys
from urllib.parse import urlparse, quote
from pathlib import Path
import logging
import argparse
from fastapi import FastAPI, Request, Form, Depends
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

#
# Exceptions
#
HTML_404_PAGE = "<h1>404</h1>"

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
    
# since we are off by a sub-dir
G.ookeekdir = G.ookeekdir.parent.parent/"eeks"
eek.collectEeks(G.ookeekdir)

def get_ookgraph():
    return G

ookgraph_dependency = Annotated[ook.OokGraph, Depends(get_ookgraph)]

#
# Logging
#
# Adapted from
# https://medium.com/@muh.bazm/how-i-unified-logging-in-fastapi-with-uvicorn-and-loguru-6813058c48fc
# Remove existing logging handlers
for handler in logging.root.handlers[:]:
    logging.root.removeHandler(handler)
    
# Intercept standard logging
class InterceptHandler(logging.Handler):
    def emit(self, record):
        # Get corresponding Loguru level
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find caller to get correct stack depth
        frame, depth = logging.currentframe(), 2
        while frame.f_back and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )

logging.basicConfig(handlers=[InterceptHandler()], level=logging.DEBUG)

# handle logs and output to sys.stderr and file
log_format = "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
logger.add(
    sys.stderr,
    level="DEBUG",
    backtrace=True,
    diagnose=True,
    colorize=True,
    enqueue=True, # safe concurrent logging
    format=log_format,
)
logger.add(
    "logs/application.log",
    rotation="500 MB",
    compression="zip",
    level="DEBUG",
    backtrace=True,
    colorize=False,
    diagnose=True,
    enqueue=True, # safe concurrent logging
    format=log_format,
)

# Propagate Uvicorn and FastAPI up to the root logger 
loggers = ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi", "asyncio", "starlette")
for logger_name in loggers:
    logging_logger = logging.getLogger(logger_name)
    logging_logger.handlers = []
    logging_logger.propagate = True

    
#
# Mock Databases
#
# Mock user database 
users_db = { 
    "alexei": "pass", 
    "bob": "xxx" 
} 

# Dummy datastore
items = ["Item 1", "Item 2"]

#
# Exception handlers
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
              user_id: str = Depends(security.current_user)):
    return templates.TemplateResponse("items.html", {"request": request, "items": items})

@app.post("/add-item")
def add_item(request: Request,
             item: str = Form(...),
             user_id: str = Depends(security.current_user)):
    items.append(item)
    return templates.TemplateResponse("partials/item.html", {"request": request, "item": item})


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
                     username: Annotated[str, Form()],
                     password: Annotated[str, Form()],
                     next: Annotated[str, Form()]):
    '''
    Check login credentials
    '''
    logger.debug(f"Login by {username}")

    if username in users_db and users_db[username]==password:
        response = RedirectResponse(next, status_code=303)
        session_id = request.session["session_id"] = security.make_session_id()
        request.session["token_expiry"] = time.time()
        request.session["user_id"] = username
        response.set_cookie(key="ook_token", value=session_id)
        response.status_code = 303
        logger.debug(f"Redirecting to {next}")
        return response
    else:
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
    parser = argparse.ArgumentParser(description='Run Ook reference manager')
    parser.add_argument("dbfile", help='DB file')

    args = parser.parse_args()

    dbdirpath = Path(args.dbfile).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exist')

    G = ook.OokGraph((dbdirpath/"graph.db").as_posix())

    # since we are off by a sub-dir
    G.ookeekdir = G.ookeekdir.parent.parent/"eeks"
    eek.collectEeks(G.ookeekdir)
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        log_config=None, # Use the existing logging
        log_level=None, # Prevent resetting the log level
        reload=True,
    )
