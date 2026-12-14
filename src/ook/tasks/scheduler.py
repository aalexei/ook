import asyncio
from loguru import logger
from ..config import settings
from . import files

def run_once(G, importer):
    '''
    One pass of the periodic tasks. Blocking, so run it in a worker thread.
    '''
    tasks = [
        ("sync annotations", lambda: files.syncAnnotations(G)),
        # files dropped into INBOX: queued for the importer's worker
        ("scan inbox", importer.scan_inbox),
    ]
    if settings.bibfile is not None:
        tasks.append(("generate bibfile", lambda: files.generate_bibfile(G, settings.bibfile)))

    for name, task in tasks:
        try:
            task()
        except Exception:
            # A failing task should not stop the others
            logger.exception(f"Background task '{name}' failed")

async def run_periodically(G, importer):
    '''
    Run the periodic tasks every settings.background_seconds until cancelled
    '''
    while True:
        await asyncio.sleep(settings.background_seconds)
        logger.debug("Background tasks running...")
        await asyncio.to_thread(run_once, G, importer)
