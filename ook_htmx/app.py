from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.staticfiles import StaticFiles
from starlette.routing import Route, Mount
from starlette.templating import Jinja2Templates
from starlette.responses import JSONResponse
import uvicorn
import argparse, logging
from pathlib import Path
import sys, json

sys.path.insert(0, '..')
from ook_core import ook, eek
import util


logger = logging.getLogger()
handler = logging.FileHandler('/tmp/ook.log')
formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)

# This assumes it will be run from the parent directory
templates = Jinja2Templates(directory='templates')


async def index(request):
    template = "index.html"
    G = request.app.state.G

    # grab last modified nodes
    nodes = G.fetch("(n:Document)", ORDER='n.data.mtime DESC', LIMIT=100)
    group_edges = nodes.outE('e.kind = "In"')
    groups = group_edges.end

    elements = []
    for n in nodes|groups:
        d = {}
        kind = n['kind']
        d['id'] = n['uid']
        d['kind'] = kind
        d['label'] = util.defaultNodeLabel(n)
        elements.append({'data': d})

    for e in group_edges:
        d = {}
        kind = e['kind']
        d['id'] = e['uid']
        d['kind'] = kind
        d['label'] = kind
        d['source'] = e['startuid']
        d['target'] = e['enduid']
        elements.append({'data': d})

    # print(elements)
    context = {"request": request, "elements":elements}
    return templates.TemplateResponse(template, context)

async def graph_test(request):
    template = "graph.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context)

async def detail(request):
    nid = request.query_params.get('selected',None)
    form = await request.form()
    ids = form['selected'].split(',')

    # Grab list of items if in DB
    G = request.app.state.G
    items = []
    for id in ids:
        n=G.getuid(id)
        if n is not None:
            items.append(n)
        else:
            logging.warn(f'Item {id} not in DB')

    # Depending on exactly what is selected we display different info

    # Single item views, attache extra info as necessary
    if len(items)==1:
        item = items[0]
        kind = item['kind']
        context = {"request": request, "item": item}
        if kind == 'Document':
            template = "detail_document.html"
            context['authors'] = ook.getAuthorList(item)
            # print(context['authors'])

        elif kind == 'Person':
            template = "detail_person.html"

        elif kind == 'Group':
            template = "detail_group.html"

        elif kind == 'File':
            template = "detail_file.html"

        elif kind == 'Source':
            template = "detail_source.html"

        elif kind == 'Missing':
            template = "detail_missing.html"

        else:
            template = "detail_item.html"

    else:
        context = {"request": request, "items": items}
        template = "detail_items.html"
    #print(nid, form)
    #print(request.path_params, request.headers, request.url)
    #print(await request.form())
    return templates.TemplateResponse(template, context)

async def expand(request):
    data=[
        {'data':{ 'id': 'a', 'kind':'Document', 'label':'Document A'}},
        {'data':{ 'id': 'w1', 'kind':'Document', 'label':'Document W1'}},
        {'data':{ 'id': 'w2', 'kind':'Document', 'label':'Document W2'}},
        {'data':{ 'id': 'e1', 'source':'w1', 'target':'w2', 'label':'In'}},
        {'data':{ 'id': 'e2', 'source':'a', 'target':'w1', 'label':'Extends'}},
        ]

    return JSONResponse(data)

async def error(request):
    """
    An example error. Switch the `debug` setting to see either tracebacks or 500 pages.
    """
    raise RuntimeError("Oh no")


async def not_found(request: Request, exc: HTTPException):
    """
    Return an HTTP 404 page.
    """
    template = "404.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context, status_code=404)


async def server_error(request: Request, exc: HTTPException):
    """
    Return an HTTP 500 page.
    """
    template = "500.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context, status_code=500)

async def clicked(request: Request):
    template = "click.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context)


routes = [
    Route('/', index),
    Route('/graph', graph_test),
    Route('/detail', detail, methods=["GET","POST"]),
    Route('/error', error),
    Route('/expand', expand),
    Route('/clicked', clicked, methods=["POST"]),
    Mount('/static', app=StaticFiles(directory='static'), name='static')
]

exception_handlers = {
    404: not_found,
    500: server_error
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run Ook reference manager')

    parser.add_argument("dbfile", nargs='?',  help='DB file')
    parser.add_argument("-v",  action='store_true', help="be verbose")

    args = parser.parse_args()

    dbdirpath = Path(args.dbfile).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exist')

    G = ook.OokGraph((dbdirpath/"graph.db").as_posix())
    eek.collectEeks(G.ookeekdir)

    app = Starlette(debug=True, routes=routes, exception_handlers=exception_handlers)
    app.state.G = G

    uvicorn.run(app, host='0.0.0.0', port=8889)
