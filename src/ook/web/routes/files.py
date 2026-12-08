import logging
from fastapi import APIRouter, Request, Form, File, UploadFile
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from loguru import logger
from ...core import ook
from ...core.exceptions import ResourceNotFoundException, ValidationException
from ...tasks import files
from ..deps import Graph, CurrentUser
from ..templating import templates

router = APIRouter()

@router.get("/view/{uid}", response_class=HTMLResponse)
def file_view(request: Request, G: Graph, uid: str, username: CurrentUser):

    item = G.getuid(uid)
    if item is None:
        raise ResourceNotFoundException(f"No item with uid {uid}")

    # TODO this seems fragile
    if item['kind'] == "Document":
        # Get or create annotation?
        dnode = item
        # Main PDF or annotated if it exists
        fnode = ook.getAnnotatedOrMain(dnode)


    elif item['kind'] == "File":
        # Does this have an annotated version?
        fnode = ook.getAnnotatedOrSelf(item)
        dnode = ook.getDocumentParent(item)
    else:
        raise ValidationException(f"Item {uid} is not viewable")

    if 'annotate' in dnode:
        # Update from shared and potentially annotated version
        files.pullAnnotated(dnode, remove=False)

    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                    email=username).one

    if 'djvu' in fnode.get('mime_type',''):
        name = dnode.get('citekey', 'Document')+".djvu"

        theme = user.get('theme','dark')
        if theme in ["dark","dracula","dim","forest","luxury","sunset"]:
            djvutheme = "dark"
        else:
            djvutheme = "light"

        context = {
            "fileName": name,
            "citekey": dnode.get('citekey','???'),
            "duid": dnode['uid'],
            "dnode": dnode,
            "fuid": fnode['uid'],
            "dbname": G.dbname,
            "theme": theme,
            "djvutheme": djvutheme,
        }
        return templates.TemplateResponse(request=request, name="djvu.html", context=context)

    else:
        name = dnode.get('citekey', 'Document')+".pdf"

        context = {
            "username": username,
            "graphname": G.dbname,
            "fileName": name,
            "citekey": dnode.get('citekey','???'),
            "duid": dnode['uid'],
            "dnode": dnode,
            "fuid": fnode['uid'],
            "dbname": G.dbname,
            "theme": user.get('theme','dark'),
            # Author recorded on annotations: the user's name, else their login
            "author": user.get('name') or username,
        }

        # TODO try out various viewers
        # viewer = "pdfjs.html"
        viewer = "embedpdf.html"
        return templates.TemplateResponse(request=request, name=viewer, context=context)


@router.get("/file/{uid}", response_class=StreamingResponse)
def get_file(request: Request, G: Graph, uid: str, username: CurrentUser):

    # Sometimes the parameter will have a file ending eg djvu
    # TODO is this still true? When
    uid = uid.split('.')[0]

    item = G.getuid(uid)
    if item is None:
        raise ResourceNotFoundException(f"No item with uid {uid}")

    if item['kind'] == 'Document':
        fnode = item.outN('n.kind=="File"', ORDER='e.data.order').one
        name = item.get('citekey', 'Document')+".pdf"
    else:
        fnode = item
        name = 'Document.pdf'

    full_path = G.filepath(fnode)

    def iterfile():
        with open(full_path, mode="rb") as file_like:
            yield from file_like

    return StreamingResponse(iterfile(),
                             media_type=fnode['mime_type'])

@router.post("/upload")
def upload_annotated_pdf(request: Request,
           G: Graph,
           username: CurrentUser,
           fuid: str = Form(...),
           uploadfile: UploadFile = File(...),
           ):

    logger.debug(f"Annotated upload by {username} fuid:{fuid} filename:{uploadfile.filename}")

    fnode = G.getuid(fuid)

    if fnode is None:
        logging.error(f"UID of annotated file {fnode} not in DB!")
        return Response()
    elif fnode['kind'] != 'File':
        logging.error(f"Node {fnode} is not a File!")
        return Response()

    ook.saveAnnotated(fnode, uploadfile.file.read())

    return Response(status_code=201)
