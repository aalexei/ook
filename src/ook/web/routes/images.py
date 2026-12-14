'''
A user's uploaded images (e.g. for space backgrounds): serving, uploading, renaming, deleting.
'''
from typing import Annotated, Literal
from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from ...core import images
from ...core.exceptions import ValidationException
from ..deps import Graph, UserNode
from ..templating import templates

router = APIRouter()

# User uploads (SVG can contain scripts): never let one run as a page of this site
IMAGE_HEADERS = {
    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    'X-Content-Type-Options': 'nosniff',
    # an image's content never changes for its uid
    'Cache-Control': 'private, max-age=31536000, immutable',
}

def image_list(request, G, user, errors=()):
    items = [{'image': i, 'spaces': images.spaces_using(user, i)} for i in images.user_images(user)]
    return templates.TemplateResponse(request=request, name="images/list.html",
                                      context={"items": items, "errors": errors})

@router.get("/x/images", response_class=HTMLResponse)
def images_dialog(request: Request, G: Graph, user: UserNode):
    return templates.TemplateResponse(request=request, name="images/manage.html",
                                      context={"items": [{'image': i, 'spaces': images.spaces_using(user, i)}
                                                         for i in images.user_images(user)], "errors": ()})

@router.get("/x/images/{uid}")
def image_file(G: Graph, user: UserNode, uid: str):
    image = images.owned_image(G, user, uid)
    return FileResponse(G.filepath(image), media_type=image['mime_type'], headers=IMAGE_HEADERS)

@router.post("/x/images", response_class=HTMLResponse)
def upload_images(request: Request, G: Graph, user: UserNode,
                  files: Annotated[list[UploadFile], File()] = [],
                  view: Annotated[Literal['manage', 'picker'], Form()] = 'manage'):
    '''
    Upload images. Returns the image list (My images) or the background picker,
    with the last uploaded image selected.
    '''
    errors, last = [], None
    for upload in files:
        try:
            last, _ = images.add_image(G, user, upload.filename or 'image', upload.file.read())
        except ValidationException as x:
            errors.append(f"{upload.filename}: {x.message}")
    if view == 'picker':
        return templates.TemplateResponse(request=request, name="images/picker.html", context={
            "images": images.user_images(user), "selected": f"image:{last['uid']}" if last else None, "errors": errors})
    return image_list(request, G, user, errors)

@router.post("/x/images/{uid}/name", response_class=HTMLResponse)
def rename(request: Request, G: Graph, user: UserNode, uid: str, name: Annotated[str, Form()] = ''):
    image = images.owned_image(G, user, uid)
    try:
        images.rename_image(image, name)
    except ValidationException as x:
        return image_list(request, G, user, [x.message])
    return image_list(request, G, user)

@router.delete("/x/images/{uid}", response_class=HTMLResponse)
def delete(request: Request, G: Graph, user: UserNode, uid: str):
    images.delete_image(G, user, images.owned_image(G, user, uid))
    return image_list(request, G, user)
