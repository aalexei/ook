'''
Adding documents: upload files (Add dialog) to be imported by the ImportQueue
'''
from pathlib import Path
from typing import Annotated
from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import HTMLResponse
from ...core import ook
from ...core.importer import importable
from ...storage import graphydb
from ..deps import Graph, CurrentUser
from ..templating import templates

router = APIRouter()

@router.get("/x/add", response_class=HTMLResponse)
def add_dialog(request: Request, username: CurrentUser):
    return templates.TemplateResponse(request=request, name="add/dialog.html", context={})

@router.post("/x/add", response_class=HTMLResponse)
def add_files(request: Request, G: Graph, username: CurrentUser,
              files: Annotated[list[UploadFile], File()] = []):
    '''
    Put uploaded PDF/DjVu files in INBOX and queue them for import
    '''
    importer = request.app.state.importer
    G.inboxpath.mkdir(parents=True, exist_ok=True)
    jobs, rejected = [], []
    for upload in files:
        name = Path(upload.filename or '').name
        if not importable(name):
            rejected.append(name or '(no name)')
            continue
        # don't trust the supplied name for the stored file
        target = G.inboxpath/(graphydb.generateUUID() + Path(name).suffix.lower())
        ook.atomicWrite(target, upload.file.read())
        jobs.append(importer.submit(target, name=name, owner=username))
    return templates.TemplateResponse(request=request, name="add/jobs.html",
                                      context={"jobs": jobs, "rejected": rejected})

@router.get("/x/add/jobs", response_class=HTMLResponse)
def add_jobs(request: Request, username: CurrentUser, ids: str = ''):
    '''
    Current state of the user's import jobs (polled by the dialog until all are done)
    '''
    jobs = request.app.state.importer.jobs([i for i in ids.split(',') if i], owner=username)
    return templates.TemplateResponse(request=request, name="add/jobs.html",
                                      context={"jobs": jobs, "rejected": [], "poll_only": True})
