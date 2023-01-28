from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.staticfiles import StaticFiles
from starlette.routing import Route, Mount
from starlette.templating import Jinja2Templates
from starlette.responses import JSONResponse
import uvicorn

# This assumes it will be run from the parent directory
templates = Jinja2Templates(directory='ook_htmx/templates')


async def homepage(request):
    template = "index.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context)

async def graph_test(request):
    template = "graph.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context)

async def detail(request):
    template = "detail.html"
    nid = request.query_params.get('selected',None)
    form = await request.form()
    ids = form['selected'].split(',')
    print('Got: ',ids)
    context = {"request": request, "id": ','.join(ids)}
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
    Route('/', homepage),
    Route('/graph', graph_test),
    Route('/detail', detail, methods=["GET","POST"]),
    Route('/error', error),
    Route('/expand', expand),
    Route('/clicked', clicked, methods=["POST"]),
    Mount('/static', app=StaticFiles(directory='ook_htmx/static'), name='static')
]

exception_handlers = {
    404: not_found,
    500: server_error
}

app = Starlette(debug=True, routes=routes, exception_handlers=exception_handlers)


if __name__ == "__main__":
    uvicorn.run(app, host='0.0.0.0', port=8889)
