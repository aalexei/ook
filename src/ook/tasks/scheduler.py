import asyncio
from loguru import logger
from ..config import settings
from . import files

def run_once(G):
    '''
    One pass of the periodic tasks. Blocking, so run it in a worker thread.
    '''
    tasks = [
        ("sync annotations", lambda: files.syncAnnotations(G)),
        ("scan inbox", lambda: files.scanInbox(G)),
    ]
    if settings.bibfile is not None:
        tasks.append(("generate bibfile", lambda: files.generate_bibfile(G, settings.bibfile)))

    for name, task in tasks:
        try:
            task()
        except Exception:
            # A failing task should not stop the others
            logger.exception(f"Background task '{name}' failed")

async def run_periodically(G):
    '''
    Run the periodic tasks every settings.background_seconds until cancelled
    '''
    while True:
        await asyncio.sleep(settings.background_seconds)
        logger.debug("Background tasks running...")
        await asyncio.to_thread(run_once, G)
