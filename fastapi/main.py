import time
import sys
from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel
from typing import Annotated
import logging
from loguru import logger
import settings
import security

app = FastAPI(title=settings.TITLE, version=settings.VERSION)
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")
app.add_middleware(SessionMiddleware, secret_key='some-secret-key')

#logger = logging.getLogger('uvicorn.error')

# Remove the default handler
logger.remove()

# Add a stylish, ready-to-parse sink
logger.add(
    sys.stdout,
    level="DEBUG",
    format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <7}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    colorize=True,
    backtrace=True,
    diagnose=True,
    enqueue=True, # safe concurrent logging
)

# Mock user database 
users_db = { 
    "alexei": "pass", 
    "bob": "xxx" 
} 

# Dummy datastore
items = ["Item 1", "Item 2"]


@app.get("/", response_class=HTMLResponse)
def get_items(request: Request):
    return templates.TemplateResponse("items.html", {"request": request, "items": items})

@app.post("/add-item")
def add_item(request: Request, item: str = Form(...)):
    items.append(item)
    return templates.TemplateResponse("partials/item.html", {"request": request, "item": item})



@app.get("/api")
async def some_api(request: Request, is_valid_session: bool = Depends(security.validate_session)):
    if not is_valid_session:
        logger.debug("/api: redirecting to logout")
        return RedirectResponse("/logout", status_code=303)
    
    return {"message": "Welcome to the protected route!"}


@app.get("/login", response_class=HTMLResponse)
async def login_get(request: Request):
    '''
    Present a login form
    '''
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login_post(request: Request,
                     username: Annotated[str, Form()],
                     password: Annotated[str, Form()],
                     response: RedirectResponse = RedirectResponse("/some-api", status_code=303)):
    '''
    Check login credentials
    '''
    
    if username in users_db and users_db[username]==password:
        session_id = request.session["session_id"] = security.make_session_id()
        request.session["token_expiry"] = time.time() 
        response.set_cookie(key="ook_token", value=session_id)
        response.status_code = 303
        logger.debug("Login:", request.session)
        return response
    else:
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": "Incorrect Login"}
        )

@app.get("/logout")
async def logout(request: Request, response: RedirectResponse):
    request.session.clear()
    response.delete_cookie(key="ook_token")
    return RedirectResponse("/login", status_code=303)

