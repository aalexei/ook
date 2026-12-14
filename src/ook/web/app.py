import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles as BaseStaticFiles
import uvicorn
from ..config import settings
from ..core import ook, spaces
from ..core.importer import ImportQueue
from ..tasks import scheduler
from .. import eeks, log
from .templating import WEBDIR
from .exception_handlers import register_exception_handlers
from .routes import auth, pages, files, space, dav, add, images

class StaticFiles(BaseStaticFiles):
    '''
    Static files that the browser checks with the server before reuse. Without a
    Cache-Control header browsers guess how long files stay fresh, and kept running
    an old space.js after an update. An unchanged file costs only a 304 (ETag).
    '''
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers['Cache-Control'] = 'no-cache'
        return response

@asynccontextmanager
async def lifespan(app: FastAPI):
    '''
    Open the library and run the periodic background tasks for the life of the app
    '''
    G = ook.OokGraph(settings.library.expanduser().resolve().as_posix())
    eeks.collectEeks(G.ookeekdir)
    # Every user gets exactly one scratch space (also converts older libraries)
    spaces.ensure_scratch_spaces(G)
    app.state.G = G
    # Imports (Add dialog, WebDAV Inbox/, INBOX folder) run one at a time in a worker thread
    importer = ImportQueue(G)
    importer.start()
    app.state.importer = importer

    task = None
    if settings.background_seconds > 0:
        # keep a reference so the task isn't garbage collected
        task = asyncio.create_task(scheduler.run_periodically(G, importer))

    yield

    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    await asyncio.to_thread(importer.stop)
    G.close()

def create_app() -> FastAPI:
    '''
    Build the FastAPI app: middleware, routers and exception handlers
    '''
    log.setup_logging()

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=WEBDIR/"static"), name="static")

    register_exception_handlers(app)

    app.include_router(auth.router)
    app.include_router(pages.router)
    app.include_router(files.router)
    app.include_router(space.router)
    app.include_router(dav.router)
    app.include_router(add.router)
    app.include_router(images.router)

    return app

app = create_app()

#
# Launch server
#
def run():
    uvicorn.run(
        "ook.web.app:app",
        host=settings.host,
        port=settings.port,
        log_config=None, # Use the existing logging
        log_level=None, # Prevent resetting the log level
        reload=settings.reload,
        reload_dirs=[WEBDIR.parent.as_posix()],
        ssl_keyfile=settings.ssl_keyfile if settings.ssl_enabled else None,
        ssl_certfile=settings.ssl_certfile if settings.ssl_enabled else None,
    )

if __name__ == "__main__":
    run()
