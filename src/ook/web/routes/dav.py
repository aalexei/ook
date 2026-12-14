'''
WebDAV: the library as a virtual filesystem (see dav/resources.py) for Finder,
annotation apps and other WebDAV clients. Authentication is HTTP Basic.

A port of the ook_htmx handler, kept deliberately simple as a reference:
- PROPFIND (depth 0 or 1), GET, HEAD, OPTIONS
- PUT into Inbox/ adds a file for import; PUT onto a file saves its annotated copy
- LOCK/UNLOCK are acknowledged but not enforced (needed for Finder to write)
- MKCOL, DELETE, MOVE and COPY are not supported (405)
'''
import uuid
from pathlib import Path
from xml.etree.ElementTree import ParseError
from xml.sax.saxutils import escape
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from loguru import logger
from ...core import ook
from ...dav import resources as dav
from ...storage import graphydb
from .. import security

router = APIRouter()

METHODS = ["OPTIONS", "PROPFIND", "GET", "HEAD", "PUT", "LOCK", "UNLOCK"]
XML = 'application/xml; charset="utf-8"'

@router.api_route("/dav", methods=METHODS)
@router.api_route("/dav/{path:path}", methods=METHODS)
async def webdav(request: Request, path: str = ''):
    body = await request.body() if request.method in ('PROPFIND', 'PUT', 'LOCK') else b''
    # authentication (bcrypt), database and file work happen off the event loop
    return await run_in_threadpool(handle, request.app.state.G, request.method, request.headers, path, body,
                                   request.app.state.importer)

def handle(G, method, headers, path, body, importer=None):
    username = security.basic_auth_user(G, headers.get('authorization'))
    if username is None:
        return Response(status_code=401, headers={'WWW-Authenticate': 'Basic realm="Ook WebDAV"'})

    dpath = dav.DPath(path)
    logger.debug(f"WebDAV {method} {dpath.href} by {username}")
    try:
        if method == 'OPTIONS':
            return Response(status_code=200, headers={
                'Allow': ', '.join(METHODS),
                'DAV': '1, 2',  # Finder needs class 2 (locking), otherwise it mounts read-only
                'MS-Author-Via': 'DAV',
            })
        elif method == 'PROPFIND':
            return propfind(G, dpath, headers.get('depth', 'infinity'), body)
        elif method in ('GET', 'HEAD'):
            return get_file(G, dpath)
        elif method == 'PUT':
            return put(G, dpath, body, importer, username)
        elif method == 'LOCK':
            return lock(body)
        elif method == 'UNLOCK':
            return Response(status_code=204)
    except dav.DavNotFound:
        return Response(status_code=404)
    except dav.DavForbidden:
        return Response(status_code=403)
    except dav.DavError:
        return Response(status_code=500)
    except ParseError:
        return Response(status_code=400)

def propfind(G, dpath, depth, body):
    if depth == 'infinity':
        # RFC 4918 allows refusing infinite depth on collections
        return Response(status_code=403, media_type='text/plain', content='propfind-finite-depth')
    props = dav.propsRequestParse(body)
    return Response(status_code=207, media_type=XML, content=dav.propsResponse(G, dpath, depth, props))

def get_file(G, dpath):
    '''
    GET and HEAD of a file: the annotated version if there is one
    '''
    fnode = dav.getFileNode(G, dpath)
    annotated = fnode.outE('e.kind = "Annotated"').one
    if annotated is not None:
        fnode = annotated.end
    return FileResponse(path=G.filepath(fnode), media_type=fnode.get('mime_type'), filename=dpath.name)

def put(G, dpath, body, importer=None, username=None):
    if len(dpath) == 0:
        raise dav.DavForbidden()

    if dpath[0] == 'Inbox':
        if dpath.dotfile:
            # macOS metadata files (._name): accept so Finder is happy, but don't import
            return Response(status_code=201)
        # Don't trust the supplied name; written atomically so the import scan
        # only sees the file once it is complete
        G.inboxpath.mkdir(parents=True, exist_ok=True)
        target = G.inboxpath/(graphydb.generateUUID() + Path(dpath.name).suffix)
        ook.atomicWrite(target, body)
        logger.info(f"WebDAV: added {dpath.name} to the inbox as {target.name}")
        if importer is not None:
            # import now rather than at the next inbox scan
            importer.submit(target, name=dpath.name, owner=username)
        return Response(status_code=201)

    # Saving a file: the content goes into its annotated copy
    fnode = dav.getFileNode(G, dpath)
    anode = ook.saveAnnotated(fnode, body)
    logger.info(f"WebDAV: saved {dpath.name} into {anode['uid']}")
    return Response(status_code=201)

def lock(body):
    '''
    Acknowledge a lock without enforcing it (enough for clients that require locking to write)
    '''
    info = dav.lockParse(body)
    token = f"opaquelocktoken:{uuid.uuid4()}"
    scope = 'shared' if info['scope'] == '{DAV:}shared' else 'exclusive'
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock>'
           '<D:locktype><D:write/></D:locktype>'
           f'<D:lockscope><D:{scope}/></D:lockscope>'
           '<D:depth>Infinity</D:depth>'
           f'<D:owner><D:href>{escape(info["owner"])}</D:href></D:owner>'
           '<D:timeout>Second-3600</D:timeout>'
           f'<D:locktoken><D:href>{token}</D:href></D:locktoken>'
           '</D:activelock></D:lockdiscovery></D:prop>\n')
    return Response(status_code=200, media_type=XML, content=xml, headers={'Lock-Token': f'<{token}>'})
