# {{{ Imports
import time
import sys
import re
from urllib.parse import urlparse, quote
from pathlib import Path
import logging
import argparse
from fastapi import FastAPI, Request, Form, Depends, HTTPException, File, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
import uvicorn
from pydantic import BaseModel
from typing import Annotated
from loguru import logger

from ..config import settings
from ..core import ook, parsing, bibtex
from ..storage import graphydb
from ..tasks import files
from .. import eeks, log
from . import security, util
# }}}

WEBDIR = Path(__file__).parent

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
templates = Jinja2Templates(directory=WEBDIR/"templates")
app.mount("/static", StaticFiles(directory=WEBDIR/"static"), name="static")
app.add_middleware(SessionMiddleware, secret_key=settings.SESSION_SECRET)
dbdirpath = settings.LIBRARY.expanduser().resolve()
G = ook.OokGraph(dbdirpath.as_posix())

log.set_logger()

eeks.collectEeks(G.ookeekdir)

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
    NMAX = 30  # Maximum items to retrieve
    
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
            nodes = G.fetch("(n)", ORDER=ORDER, LIMIT=NMAX)
        else:
            nodes = G.fetch("(n)", n_fts=q, ORDER=ORDER, LIMIT=NMAX)
    except Exception as x:
        logger.error(x)
        error = str(x)
        nodes = []

    if len(rating)>0:
        nodes = [n for n in nodes if str(n.get('rating',0)) in rating]
    # limit in python so rating filter works (rating not always present)
    # nodes = nodes[:50]
    # TODO also remove Space and User kinds

    for n in nodes:
        util.enhanceItem(n)
        n['_icon'] = ook.getIcon(n)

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

        if kind == "Document":
            Fs = node.outN('n.kind = "File"', ORDER='e.data.order')
            node['_files'] = Fs
            # files = []
            # for F in Fs:
            #     files.append(F)
            # node['_files'] = files
                # af = Fs.outN('e.kind = "Annotated"').one
        # anode = fnode.outN('e.kind = "Annotated"').one
        # if anode is not None:
        #     return anode
        # else:
        #     return fnode



        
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
    

@app.get("/view/{uid}", response_class=HTMLResponse)
def file_view(request: Request,
              G: ookgraph_dependency,
              uid: str,
              username: str = Depends(security.current_user),
               ):
    
    item = G.getuid(uid)

    # TODO this seems fragile
    if item['kind'] == "Document":
        # Get or create annotation?
        dnode = item
        # Main PDF or annotated if it exists
        fnode = ook.getAnnotatedOrMain(dnode)

        
    elif item['kind'] == "File":
        # Does this have an annotated version?
        fnode = ook.getAnnotatedOrSelf(item)
        dnode = ook.getDocumentParent(item)
    else:
        raise Exception("UID %s is not annotatable "%uid)

    if 'annotate' in dnode:
        # Update from shared and potentially annotated version
        files.pullAnnotated(dnode, remove=False)

    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                    email=username).one

    if 'djvu' in fnode.get('mime_type',''):
        name = dnode.get('citekey', 'Document')+".djvu"

        theme = user.get('theme','dark')
        if theme in ["dark","dracula","dim","forest","luxury","sunset"]:
            djvutheme = "dark"
        else:
            djvutheme = "light"

        context = {
            "request": request,
            "fileName": name,
            "citekey": dnode.get('citekey','???'),
            "duid": dnode['uid'],
            "dnode": dnode,
            "fuid": fnode['uid'],
            "dbname": G.dbname,
            "theme": theme,
            "djvutheme": djvutheme,
        }
        return templates.TemplateResponse("djvu.html", context)

    else:
        name = dnode.get('citekey', 'Document')+".pdf"

        # APIKey = settings.ADOBE_APIKEYS.get(request.url.hostname,"")

        context = {
            "request": request,
            "fileName": name,
            "citekey": dnode.get('citekey','???'),
            "duid": dnode['uid'],
            "dnode": dnode,
            "fuid": fnode['uid'],
            # "APIKey": APIKey,
            "dbname": G.dbname,
            "theme": user.get('theme','dark'),
        }
        
        return templates.TemplateResponse("pdf.html", context)


@app.get("/file/{uid}", response_class=StreamingResponse)
def get_file(request: Request,
              G: ookgraph_dependency,
              uid: str,
              username: str = Depends(security.current_user),
               ):

    # Sometimes the parameter will have a file ending eg djvu
    # TODO is this still true? When
    uid = uid.split('.')[0]

    item = G.getuid(uid)

    if item['kind'] == 'Document':
        fnode = item.outN('n.kind=="File"', ORDER='e.data.order').one
        name = item.get('citekey', 'Document')+".pdf"
    else:
        fnode = item
        name = 'Document.pdf'

    full_path = G.filepath(fnode)

    def iterfile(): 
        with open(full_path, mode="rb") as file_like:
            yield from file_like

    return StreamingResponse(iterfile(),
                             media_type=fnode['mime_type'])

@app.post("/upload")
async def upload_annotated_pdf(request: Request,
           G: ookgraph_dependency,
           fuid: str = Form(...),
           uploadfile: UploadFile = File(...),
           username: str = Depends(security.current_user),
           ):
    
    logger.debug(f"Annotated upload by {username} fuid:{fuid} filename:{uploadfile.filename}")

    fnode = G.getuid(fuid)

    if fnode is None:
        logging.error(f"UID of annotated file {fnode} not in DB!")
        return Response()
    elif fnode['kind'] != 'File':
        logging.error(f"Node {fnode} is not a File!")
        return Response()

    # Check node is an annotated file
    ine = fnode.inE('e.kind = "Annotated"')
    if len(ine)==0:
        # this is not an annotated file
        outN = fnode.outN('e.kind = "Annotated"').one
        if outN is not None:
            # go to annotated file
            logging.debug("Adjusting to child annotated file")
            fnode = outN
        else:
            # create new annotated file
            logging.info("Creating new child annotated file")

            fpath = G.filepath(fnode)
            # first copy filenode under new uid
            out = ook.addFile(G, fpath, allow_duplicates=True)
            if out['status'] == 'error':
                logging.warning("Unable to add annotation copy, error %s", out['error'])
                return Response()

            anode = out['node']
            G.Edge(fnode,'Annotated',anode).save()

            # now treat new file as the target
            fnode = anode
    else:
        logging.info(f'Saving annotations into node {fnode}')

    fpath = G.filepath(fnode)

    fp = fpath.open('wb')
    content = uploadfile.file.read()
    fp.write(content)
    fp.close()

    ook.addFileStats(fnode, fpath)

    fnode.save()

    ook.updatePostEdit(fnode)

    dnode = ook.getDocumentFromNode(fnode)
    if 'annotate' in dnode:
        # Update from shared annottated version
        files.pushAnnotated(dnode)

    return Response(status_code=201)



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
def run():
    uvicorn.run(
        "ook.web.app:app",
        host=settings.HOST,
        port=settings.PORT,
        log_config=None, # Use the existing logging
        log_level=None, # Prevent resetting the log level
        reload=True,
        reload_dirs=[WEBDIR.parent.as_posix()],
    )

if __name__ == "__main__":
    run()
