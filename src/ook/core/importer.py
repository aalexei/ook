'''
Importing files (PDF, DjVu) as new documents.

Every import, from the web Add dialog, WebDAV Inbox/ or files dropped into the
library's INBOX folder, goes through one ImportQueue: a single worker thread imports
the files one at a time (the eeks call external tools and fetch metadata over the
network, so an import takes seconds) and records each job's outcome so the web UI
can show it.

Files wait in INBOX until imported. Afterwards they move to TRASH (imported, or
already in the library) or to FAILED with an .error.txt note, so a file that can't
be imported isn't retried. Anything left in INBOX (e.g. after a restart) is queued
again by scan_inbox().
'''
import logging
import queue
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from . import ook

SUFFIXES = {'.pdf', '.djvu', '.djv'}
# Finished jobs are kept this long for the UI to show
KEEP_SECONDS = 3600

def importable(path):
    path = Path(path)
    return path.suffix.lower() in SUFFIXES and not path.name.startswith('.')

def import_file(G, path):
    '''
    Import one file as a new Document (File node, extracted text, metadata, people, source).
    Returns {'status': 'new'|'exists', 'document': {...}} or {'status': 'failed', 'error': ...}
    '''
    try:
        result = ook.addDocumentNodeFromFile(G, Path(path))
    except Exception as x:
        logging.exception("Import of %s failed", path)
        return {'status': 'failed', 'error': str(x) or x.__class__.__name__}
    if result['status'] == 'error':
        return {'status': 'failed', 'error': result.get('error', 'Unknown error')}

    dnode = result['document']
    if result['status'] == 'ok':
        for step in (ook.linkOrCreatePeople, ook.linkOrCreateSource):
            try:
                step(dnode)
            except Exception:
                logging.exception("%s failed for %s", step.__name__, dnode['uid'])
        ook.updatePostEdit(dnode)
    return {'status': 'new' if result['status'] == 'ok' else 'exists',
            'document': {'uid': dnode['uid'], 'citekey': dnode.get('citekey'), 'title': dnode.get('title')}}

@dataclass
class ImportJob:
    id: str
    name: str                      # the file's original name, for display
    path: Path                     # where it waits, in INBOX
    owner: str | None = None       # uploading user; None for files found in INBOX
    status: str = 'queued'         # queued, importing, new, exists, failed
    error: str | None = None
    document: dict | None = None   # {'uid', 'citekey', 'title'} when imported or already present
    finished: float | None = None

    @property
    def done(self):
        return self.status in ('new', 'exists', 'failed')

class ImportQueue:
    def __init__(self, G):
        self.G = G
        self._jobs = {}            # id -> ImportJob
        self._waiting = set()      # paths queued or being imported
        self._lock = threading.Lock()
        self._queue = queue.Queue()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="ook-importer", daemon=True)
        self._thread.start()
        self.scan_inbox()

    def stop(self, timeout=30):
        '''
        Stop after the current import (queued files stay in INBOX for next time)
        '''
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout)

    def submit(self, path, name=None, owner=None):
        path = Path(path)
        with self._lock:
            job = ImportJob(id=uuid.uuid4().hex, name=name or path.name, path=path, owner=owner)
            self._jobs[job.id] = job
            self._waiting.add(path)
        self._queue.put(job)
        return job

    def scan_inbox(self):
        '''
        Queue importable files in INBOX that aren't already queued. Returns the new jobs.
        '''
        inbox = self.G.inboxpath
        if not inbox.is_dir():
            return []
        jobs = []
        for path in sorted(inbox.iterdir()):
            if path.is_file() and importable(path) and path not in self._waiting:
                jobs.append(self.submit(path))
        return jobs

    def jobs(self, ids, owner=None):
        '''
        The jobs with these ids that belong to owner
        '''
        with self._lock:
            return [self._jobs[i] for i in ids if i in self._jobs and self._jobs[i].owner == owner]

    def _run(self):
        while True:
            job = self._queue.get()
            if job is None:
                return
            try:
                self._import(job)
            except Exception:
                logging.exception("Import worker error for %s", job.path)
            finally:
                with self._lock:
                    self._waiting.discard(job.path)
                self._prune()

    def _import(self, job):
        job.status = 'importing'
        if not job.path.exists():
            job.status, job.error = 'failed', 'File no longer in INBOX'
        else:
            result = import_file(self.G, job.path)
            job.status = result['status']
            job.error = result.get('error')
            job.document = result.get('document')
            if job.status == 'failed':
                self._move_failed(job)
            else:
                self._move(job.path, self.G.trashpath, f"{job.path.stem}_{time.time_ns()}{job.path.suffix}")
        job.finished = time.time()
        logging.info("Import of %s: %s%s", job.name, job.status, f" ({job.error})" if job.error else "")

    def _move_failed(self, job):
        name = Path(job.name).name or job.path.name
        target = self._move(job.path, self.G.failedpath, name)
        (target.parent/(target.name + '.error.txt')).write_text(f"{job.name}\n{job.error}\n")

    @staticmethod
    def _move(path, directory, name):
        '''
        Move path into directory as name, adding a number if the name is taken
        '''
        directory.mkdir(parents=True, exist_ok=True)
        target = directory/name
        stem, suffix, i = target.stem, target.suffix, 1
        while target.exists():
            i += 1
            target = directory/f"{stem} ({i}){suffix}"
        shutil.move(path, target)
        return target

    def _prune(self):
        cutoff = time.time() - KEEP_SECONDS
        with self._lock:
            for i in [i for i, j in self._jobs.items() if j.done and j.finished < cutoff]:
                del self._jobs[i]
