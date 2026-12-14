'''
The space view: a cytoscape graph of a user's saved selection of items.

/space/ and /space/{name} render the page; the htmx fragments and JSON
endpoints used by the page are under /x/.
'''
import json
from typing import Annotated, Literal
from urllib.parse import quote
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel
from loguru import logger
from ...core import images, ook, spaces
from ...core.exceptions import ResourceNotFoundException, ValidationException
from .. import util
from ..deps import Graph, Space, UserNode
from ..pagination import make_page
from ..templating import templates

router = APIRouter()

def hx_redirect(url):
    return Response(headers={'HX-Redirect': url})

def hx_refresh():
    return Response(headers={'HX-Refresh': 'true'})

def space_url(space):
    return '/space/' if spaces.is_scratch(space) else '/space/' + quote(space['name'])

#
# Page
#
@router.get("/space/", response_class=HTMLResponse)
def scratch_view(request: Request, G: Graph, user: UserNode,
                 uids: str | None = None, layout: str | None = None):
    '''
    The scratch space. uids (JSON list of {uid, x?, y?}) replaces its content.
    '''
    scratch = spaces.scratch_space(user)
    if uids is not None:
        spaces.set_items(G, scratch, json.loads(uids))
    return render_space(request, G, user, scratch, run_layout=layout is not None)

@router.post("/space/")
def scratch_fill(G: Graph, user: UserNode, uids: Annotated[str, Form()]):
    '''
    Replace the scratch space content (form posts from item lists) and show it laid out
    '''
    spaces.set_items(G, spaces.scratch_space(user), json.loads(uids))
    return RedirectResponse('/space/?layout', status_code=303)

@router.get("/space/{name}", response_class=HTMLResponse)
def space_view(request: Request, G: Graph, user: UserNode, name: str, layout: str | None = None):
    if name.casefold() == spaces.SCRATCH_NAME.casefold():
        return RedirectResponse('/space/' + ('?layout' if layout is not None else ''))
    return render_space(request, G, user, spaces.space_by_name(user, name), run_layout=layout is not None)

def render_space(request, G, user, space, run_layout=False):
    # Everything the page script needs, passed as JSON
    config = {
        'spaceuid': space['uid'],
        'elements': spaces.elements(G, space),
        'pan': space.get('pan', {'x': 0.0, 'y': 0.0}),
        'zoom': space.get('zoom', 1.0),
        'runLayout': run_layout,
        'background': background_config(G, user, space),
    }
    return templates.TemplateResponse(request=request, name="space.html", context={
        "username": user['email'],
        "graphname": G.dbname,
        "space": space,
        "stats": G.stats,
        "config": config,
    })

def background_config(G, user, space):
    '''
    The space's background for the page script: an uploaded image (served with its
    stored size, which SVGs may not report) or an image URL; None if there isn't one
    '''
    background = {'scale': space.get('bgscale', 1.0), 'opacity': space.get('bgopacity', 1.0)}
    if 'bgimage' in space:
        try:
            image = images.owned_image(G, user, space['bgimage'])
        except ResourceNotFoundException:
            return None
        return background | {'url': f"/x/images/{image['uid']}",
                             'width': image.get('width'), 'height': image.get('height')}
    if 'bgurl' in space:
        return background | {'url': space['bgurl']}
    return None

#
# Managing spaces (dialogs opened from the page menu)
#

NameMode = Literal['new', 'copy', 'rename']

@router.get("/x/space/{spaceuid}/name", response_class=HTMLResponse)
def space_name_form(request: Request, space: Space, mode: NameMode = 'new'):
    '''
    Form for a name: a new empty space, a copy of this space, or renaming this space
    '''
    return templates.TemplateResponse(request=request, name="space/name_form.html",
                                      context={"space": space, "mode": mode})

@router.post("/x/space/{spaceuid}/name")
def space_name(request: Request, G: Graph, user: UserNode, space: Space,
               mode: Annotated[NameMode, Form()], name: Annotated[str, Form()] = ''):
    try:
        if mode == 'rename':
            target = spaces.rename_space(G, user, space, name)
        else:
            target = spaces.create_space(G, user, name, copy_from=space if mode == 'copy' else None)
    except ValidationException as x:
        # Show the form again with the problem
        return templates.TemplateResponse(request=request, name="space/name_form.html",
                                          context={"space": space, "mode": mode, "name": name, "error": x.message})
    return hx_redirect(space_url(target))

@router.get("/x/space/{spaceuid}/delete", response_class=HTMLResponse)
def space_delete_form(request: Request, space: Space):
    if spaces.is_scratch(space):
        raise ValidationException("The scratch space can't be deleted")
    return templates.TemplateResponse(request=request, name="space/delete.html", context={"space": space})

@router.delete("/x/space/{spaceuid}")
def space_delete(space: Space):
    spaces.delete_space(space)
    return hx_redirect('/space/')

@router.get("/x/space/{spaceuid}/switch", response_class=HTMLResponse)
def space_switch(request: Request, user: UserNode, space: Space):
    '''
    Dialog listing the user's spaces (scratch first, then by name), filtered in the browser
    '''
    return templates.TemplateResponse(request=request, name="space/switch.html", context={
        "space": space, "spaces": spaces.user_spaces(user)})

@router.get("/x/space/{spaceuid}/background", response_class=HTMLResponse)
def space_background_form(request: Request, user: UserNode, space: Space):
    if 'bgimage' in space:
        selected = f"image:{space['bgimage']}"
    else:
        selected = 'url' if 'bgurl' in space else 'none'
    return templates.TemplateResponse(request=request, name="space/background.html", context={
        "space": space, "images": images.user_images(user), "selected": selected, "errors": ()})

@router.post("/x/space/{spaceuid}/background")
def space_background(G: Graph, user: UserNode, space: Space,
                     choice: Annotated[str, Form()] = 'none', url: Annotated[str, Form()] = '',
                     scale: Annotated[float, Form()] = 1.0, opacity: Annotated[float, Form()] = 1.0):
    '''
    choice: 'none', 'url' (the url field) or 'image:<uid>' (one of the user's images)
    '''
    scale = min(max(scale, 0.01), 100.0)
    opacity = min(max(opacity, 0.0), 1.0)
    if choice.startswith('image:'):
        image = images.owned_image(G, user, choice.removeprefix('image:'))
        spaces.set_background(space, image=image['uid'], scale=scale, opacity=opacity)
    elif choice == 'url':
        spaces.set_background(space, url=url.strip(), scale=scale, opacity=opacity)
    else:
        spaces.set_background(space)
    return hx_refresh()

#
# Graph changes from the page script (JSON)
#
class Point(BaseModel):
    x: float
    y: float

class Position(Point):
    uid: str

class PositionUpdate(BaseModel):
    nodes: list[Position] = []
    pan: Point | None = None
    zoom: float | None = None

@router.post("/x/space/{spaceuid}/positions", status_code=204)
def space_positions(space: Space, update: PositionUpdate):
    spaces.update_positions(space, [p.model_dump() for p in update.nodes],
                            pan=update.pan.model_dump() if update.pan else None, zoom=update.zoom)

class Items(BaseModel):
    items: list[str]

@router.post("/x/space/{spaceuid}/hide", status_code=204)
def space_hide(space: Space, body: Items):
    spaces.hide_items(space, body.items)

@router.post("/x/space/{spaceuid}/expand/{scope}/{nodeuid}")
def space_expand(G: Graph, space: Space, scope: Literal['all', 'group', 'cite'], nodeuid: str):
    '''
    Add the node's neighbours to the space, returning the new cytoscape elements
    '''
    node = G.getuid(nodeuid)
    if node is None:
        raise ResourceNotFoundException(f"No item with uid {nodeuid}")
    return JSONResponse(spaces.expand(space, node, scope))

class BoxItem(BaseModel):
    item: str
    box: str | None = None

@router.post("/x/space/{spaceuid}/boxitem", status_code=204)
def space_box_item(space: Space, body: BoxItem):
    '''
    Put an item in a box, or take it out (box null)
    '''
    spaces.set_node_box(space, body.item, body.box)

#
# Boxes (dialog)
#
@router.get("/x/space/{spaceuid}/box", response_class=HTMLResponse)
@router.get("/x/space/{spaceuid}/box/{boxuid}", response_class=HTMLResponse)
def box_form(request: Request, space: Space, boxuid: str | None = None):
    box = space.get('boxes', {}).get(boxuid) if boxuid else None
    if boxuid and box is None:
        raise ResourceNotFoundException("No such box")
    return templates.TemplateResponse(request=request, name="space/box.html", context={
        "space": space, "box": box, "default_color": spaces.DEFAULT_BOX_COLOR})

@router.post("/x/space/{spaceuid}/box")
@router.post("/x/space/{spaceuid}/box/{boxuid}")
def box_save(space: Space, name: Annotated[str, Form()],
             bgcolor: Annotated[str, Form()] = spaces.DEFAULT_BOX_COLOR, boxuid: str | None = None):
    spaces.save_box(space, name.strip(), bgcolor, boxuid)
    return hx_refresh()

@router.delete("/x/space/{spaceuid}/box/{boxuid}")
def box_delete(space: Space, boxuid: str):
    spaces.delete_box(space, boxuid)
    return hx_refresh()

#
# Adding and removing items (dialog)
#
@router.get("/x/space/{spaceuid}/manage", response_class=HTMLResponse)
def manage_items(request: Request, space: Space):
    return templates.TemplateResponse(request=request, name="space/manage.html", context={"space": space})

@router.post("/x/space/{spaceuid}/items", response_class=HTMLResponse)
def item_list(request: Request, G: Graph, space: Space,
              query: Annotated[str, Form()] = '', current: Annotated[str | None, Form()] = None,
              page: Annotated[int, Form()] = 1):
    '''
    One page of: the items in the space (current), items matching the query, or recently changed documents
    '''
    error = None
    in_space = space.get('nodes', {})
    items = []
    pg = make_page(1, 0)
    # Parameters that reproduce this list, for the pagination controls
    params = {'current': '1'} if current is not None else {'query': query}
    try:
        if current is not None:
            uids = list(in_space)
            pg = make_page(page, len(uids))
            items = [n for n in (G.getuid(uid) for uid in uids[pg.offset:pg.offset + pg.size]) if n is not None]
        else:
            if query.strip() == '':
                chain, order, fts = '(n:Document)', 'n.data.mtime DESC', {}
            else:
                chain, order, fts = '(n)', 'n.data.ctime DESC', {'n_fts': query}
            pg = make_page(page, G.fetch(chain, COUNT=True, **fts))
            if pg.total:
                items = G.fetch(chain, ORDER=order, LIMIT=pg.size, OFFSET=pg.offset, **fts)
    except Exception as x:
        logger.error(x)
        error = str(x)

    for item in items:
        item['_selected'] = item['uid'] in in_space
        item['_icon'] = ook.getIcon(item)

    return templates.TemplateResponse(request=request, name="space/item_list.html", context={
        "space": space, "items": items, "error": error, "page": pg, "params": params})

@router.post("/x/space/{spaceuid}/items/toggle", status_code=204)
def item_toggle(G: Graph, space: Space, uid: Annotated[str, Form()],
                on: Annotated[str | None, Form()] = None):
    '''
    Checkbox in the item list: add the item to the space, or remove it (unchecked boxes send no 'on')
    '''
    if on is not None:
        item = G.getuid(uid)
        if item is None:
            raise ResourceNotFoundException(f"No item with uid {uid}")
        spaces.add_node(space, item)
    else:
        spaces.hide_items(space, [uid])

#
# Detail panel for the selected items
#
@router.post("/x/space/{spaceuid}/detail", response_class=HTMLResponse)
def detail(request: Request, G: Graph, space: Space, selected: Annotated[str, Form()] = ''):
    items = []
    for uid in filter(None, selected.split(',')):
        item = G.getuid(uid)
        if item is None:
            logger.warning(f'Item {uid} not in DB')
            continue
        util.enhanceItem(item)
        items.append(item)
    return templates.TemplateResponse(request=request, name="space/detail.html",
                                      context={"space": space, "items": items})

@router.post("/x/rating", response_class=HTMLResponse)
def set_rating(request: Request, G: Graph, user: UserNode,
               uid: Annotated[str, Form()], rating: Annotated[int, Form()]):
    if not 0 <= rating <= 5:
        raise ValidationException("Rating must be between 0 and 5")
    with G.transaction():
        doc = G.getuid(uid)
        if doc is None:
            raise ResourceNotFoundException(f"No item with uid {uid}")
        doc['rating'] = rating
        doc.save()
    return templates.TemplateResponse(request=request, name="partials/rating.html",
                                      context={"uid": uid, "rating": rating})
