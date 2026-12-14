import re
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from loguru import logger
from ...core import ook
from ...core.exceptions import ResourceNotFoundException
from .. import util
from ..deps import Graph, CurrentUser
from ..pagination import make_page
from ..templating import templates

router = APIRouter()

@router.get("/", response_class=HTMLResponse)
def home(request: Request, G: Graph, username: CurrentUser):
    stats = G.stats
    return templates.TemplateResponse(request=request, name="home.html",
                                      context={"username": username,
                                               "graphname": G.dbname,
                                               "stats": stats})

@router.get("/search", response_class=HTMLResponse)
def search(request: Request, G: Graph, username: CurrentUser,
           q: str | None = None, page: int = 1):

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
        'year':"json_extract(n.data,'$.date[0]') DESC",
        'ryear':"json_extract(n.data,'$.date[0]') ASC",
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

    # Spaces and users are not search results
    where = ["n.kind NOT IN ('Space', 'User', 'Image')"]
    if rating:
        # ra:45 matches ratings 4 or 5; unrated counts as 0
        where.append(f"COALESCE(n.data.rating, 0) IN ({','.join(rating)})")
    fts = {'n_fts': q} if q else {}

    nodes = []
    pg = make_page(1, 0)
    try:
        if order not in orders:
            raise ValueError(f"Unknown sort order 'so:{order}'")
        # N.B. fetch appends to WHERE so give each call its own list
        total = G.fetch("(n)", WHERE=list(where), COUNT=True, **fts)
        pg = make_page(page, total)
        if total:
            nodes = G.fetch("(n)", WHERE=list(where), ORDER=orders[order],
                            LIMIT=pg.size, OFFSET=pg.offset, **fts)
    except Exception as x:
        logger.error(x)
        error = str(x)

    for n in nodes:
        util.enhanceItem(n)
        n['_icon'] = ook.getIcon(n)

    query = ' '.join(part for part in (sortq, ratingq, q) if part)

    return templates.TemplateResponse(request=request, name="search.html",
                                      context={"username": username,
                                               "graphname": G.dbname,
                                               "items": nodes,
                                               "error": error,
                                               "q": query,
                                               "page": pg,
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
