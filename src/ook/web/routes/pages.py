import re
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from loguru import logger
from ...core import ook
from ...core.exceptions import ResourceNotFoundException
from .. import util
from ..deps import Graph, CurrentUser
from ..templating import templates

router = APIRouter()

@router.get("/", response_class=HTMLResponse)
def home(request: Request, G: Graph, username: CurrentUser):
    stats = G.stats
    logger.info("Here is an info")
    logger.warning("Here is a warning")
    logger.error("Here is an error")
    logger.debug("Here is a debug message")
    return templates.TemplateResponse(request=request, name="home.html",
                                      context={"username": username,
                                               "graphname": G.dbname,
                                               "stats": stats})

@router.get("/search", response_class=HTMLResponse)
def search(request: Request, G: Graph, username: CurrentUser,
           q: str | None = None):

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

    return templates.TemplateResponse(request=request, name="search.html",
                                      context={"username": username,
                                               "graphname": G.dbname,
                                               "items": nodes,
                                               "error": error,
                                               "q": query,
                                               })

@router.get("/space", response_class=HTMLResponse)
def space(request: Request, G: Graph, username: CurrentUser):
    return templates.TemplateResponse(request=request, name="space.html",
                                      context={"username": username,
                                               "graphname": G.dbname,
                                               })


@router.get("/node/{uid}", response_class=HTMLResponse)
def node(request: Request, G: Graph, uid: str, username: CurrentUser):

    node = G.getuid(uid)
    if node is None:
        raise ResourceNotFoundException(f"No item with uid {uid}")

    try:
        kind = node['kind']
        util.enhanceItem(node)

        if kind == "Document":
            Fs = node.outN('n.kind = "File"', ORDER='e.data.order')
            node['_files'] = Fs

        templatename = f"node_{kind}.html".lower()
        templates.get_template(templatename)
    except Exception as x:
        logger.error(x)
        templatename = "node_other.html"

    return templates.TemplateResponse(request=request, name=templatename,
                                      context={"username": username,
                                               "graphname": G.dbname,
                                               "node": node,
                                               })
