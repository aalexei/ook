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
async def upload_annotated_pdf(request: Request,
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

    # Check node is an annotated file
    ine = fnode.inE('e.kind = "Annotated"')
    if len(ine)==0:
        # this is not an annotated file
        outN = fnode.outN('e.kind = "Annotated"').one
        if outN is not None:
            # go to annotated file
            logging.debug("Adjusting to child annotated file")
            fnode = outN
        else:
            # create new annotated file
            logging.info("Creating new child annotated file")

            fpath = G.filepath(fnode)
            # first copy filenode under new uid
            out = ook.addFile(G, fpath, allow_duplicates=True)
            if out['status'] == 'error':
                logging.warning("Unable to add annotation copy, error %s", out['error'])
                return Response()

            anode = out['node']
            G.Edge(fnode,'Annotated',anode).save()

            # now treat new file as the target
            fnode = anode
    else:
        logging.info(f'Saving annotations into node {fnode}')

    fpath = G.filepath(fnode)

    fp = fpath.open('wb')
    content = uploadfile.file.read()
    fp.write(content)
    fp.close()

    ook.addFileStats(fnode, fpath)

    fnode.save()

    ook.updatePostEdit(fnode)

    dnode = ook.getDocumentFromNode(fnode)
    if 'annotate' in dnode:
        # Update from shared annottated version
        files.pushAnnotated(dnode)

    return Response(status_code=201)
