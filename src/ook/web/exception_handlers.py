import traceback
from urllib.parse import urlencode
from fastapi import Request
from fastapi.responses import RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from loguru import logger
from ..core import exceptions
from .templating import templates

def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"

def render_error(request: Request, status_code: int, message: str):
    '''
    Full error page for normal requests, a fragment for htmx requests
    '''
    name = "partials/error.html" if is_htmx(request) else "error.html"
    context = {"status_code": status_code, "message": message}
    return templates.TemplateResponse(request=request, name=name, context=context,
                                      status_code=status_code)

def register_exception_handlers(app):
    '''
    Register the app's exception handlers
    '''

    @app.exception_handler(exceptions.UnauthorizedException)
    async def unauthorized_handler(request: Request, exc: exceptions.UnauthorizedException):
        '''
        Send to the login page, returning here afterwards
        '''
        url = "/login?" + urlencode({"next": request.url.path, "error": exc.message})
        if is_htmx(request):
            # A redirect would be followed inside the htmx request and the
            # login page swapped into a fragment, so redirect the whole page
            return Response(status_code=401, headers={"HX-Redirect": url})
        return RedirectResponse(url, status_code=303)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        '''
        Standard HTTP errors e.g. 404 for unknown routes
        '''
        return render_error(request, exc.status_code, str(exc.detail))

    @app.exception_handler(exceptions.BaseAppException)
    async def app_exception_handler(request: Request, exc: exceptions.BaseAppException):
        logger.error(f"Application Error ({exc.status_code}): {exc.message}")
        return render_error(request, exc.status_code, exc.message)

    @app.exception_handler(Exception)
    async def catch_all_handler(request: Request, exc: Exception):
        '''
        Unexpected errors: details to the log only
        '''
        logger.error("Unhandled exception:\n{}",
                     "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
        return render_error(request, 500, "Something went wrong. Please try again later.")
