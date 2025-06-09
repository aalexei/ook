#!/usr/bin/env python3
import uvicorn
import argparse, logging
from pathlib import Path
import sys, time, random, urllib, re
import tempfile
import json
import base64, uuid
import asyncio
from starlette.applications import Starlette
from starlette.config import Config
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.staticfiles import StaticFiles
from starlette.middleware import Middleware
from starlette.middleware.authentication import (
    AuthenticationMiddleware, AuthenticationError, AuthCredentials, AuthenticationBackend )
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware
from starlette.routing import Route, Mount
from starlette.templating import Jinja2Templates
from starlette.responses import (
    PlainTextResponse,
    JSONResponse,
    RedirectResponse,
    FileResponse,
    HTMLResponse,
    Response,
    )
import security
import apsw
from security import requires
from pydantic import ValidationError
import xml.etree.ElementTree as ET

sys.path.insert(0, '..')
from ook_core import ook, eek, files, parsing, bibtex, graphydb, dav
import util

# TODO should move settings to a settings file
# if set to an email it will login that user
#AUTOLOGINUSER = None
AUTOLOGINUSER = "alexei@entropy.energy"

# If not none, will export to bib file when there are document changes
BIBFILE = '~/notes/bin/all.bib'

# Application level logging?
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)

templates = Jinja2Templates(directory='templates')
templates.env.filters['humansize'] = ook.humanSize
config = Config('.env')

# Spread when randomply placing content
initial_spread = 50

def getSpace(G, username, space_name):
    # Get user
    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                   email=username).one
    # Get the user's spaces
    spaces = ook.getSpaces(user)
    # Return space or None
    space = None
    for s in spaces:
        if s['name']==space_name:
            space = s
    return space

#@requires('authenticated', redirect='login')
async def root(request):
    return RedirectResponse(url='/space/', status_code=301)

@requires('authenticated', redirect='login')
async def spaceView(request):
    """
    Base url.
    """
    G = request.app.state.G
    # Get user and requested space
    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                   email=request.user.username).one
    space_name = request.path_params.get('space')
    if space_name is None:
        # This is the scratch space.
        space_name = ''

    spaces = ook.getSpaces(user)
    current_space = None
    for space in spaces:
        if space['name']==space_name:
            current_space = space
            break
    if current_space is None:
        raise HTTPException(status_code=404)

    # Can pass a list of uids and positions for the scratch space
    form = await request.form()
    if 'uids' in request.query_params:
        # First get uids from GET
        uids = json.loads(urllib.parse.unquote_plus(request.query_params['uids']))
    elif 'uids' in form:
        # Now try POST
        uids = json.loads(form['uids'])
    else:
        uids = []

    if current_space['name']=='' and len(uids)>0:
        # Update scatch with new items
        nodes = dict()
        edges = dict()
        for item in uids:
            gitem = G.getuid(item['uid'])
            if gitem is not None:
                d = {'uid':gitem['uid'], 'kind':gitem['kind']}
                if 'startuid' in gitem:
                    d['startuid'] = gitem['startuid']
                    d['enduid'] = gitem['enduid']
                    edges[d['uid']] = d
                else:
                    d['pos'] = (
                        item.get('x', random.uniform(-initial_spread, initial_spread)),
                        item.get('y', random.uniform(-initial_spread, initial_spread))
                    )
                    nodes[d['uid']] = d
        current_space['nodes'] = nodes
        current_space['edges'] = edges
        logging.info("Saving new scratch space")
        current_space.save()

    runlayout = 'layout' in request.query_params

    # Collect data for cytoscape graph
    rat = {5:1.0, 4:0.95, 3:0.8, 2:0.7, 1:0.75, 0:0.5}
    # rat = {5:5, 4:4, 3:3, 2:2, 1:1, 0:0}
    # rat = {5:0, 4:0.05, 3:0.1, 2:0.2, 1:0.25, 0:0.3}
    nodes = current_space.get('nodes', dict())
    edges = current_space.get('edges', dict())
    boxes = current_space.get('boxes', dict())
    elements = []
    content_changed = False
    used_boxes = set()
    for d in list(nodes.values()):
        item = G.getuid(d['uid'])
        if item is not None:
            data = {
                'group':'nodes',
                'id': d['uid'],
                'kind': d['kind'],
                'rat': rat[item.get('rating',0)],
                'label': util.defaultItemLabel(item)
            }
            if 'box' in item and item['box'] in boxes:
                data['parent'] = item['box']
            p = d.get('pos', (0.0,0.0))
            if 'box' in d and d['box'] in boxes:
                data['box'] = d['box']
                data['parent'] = f"{d['box']}-parent"
                used_boxes.add(d['box'])
            elements.append({'data': data, 'position': {'x': p[0], 'y': p[1]}})
        else:
            # UID is not longer in graph
            del nodes[d['uid']]
            content_changed = True


    for d in list(edges.values()):
        item = G.getuid(d['uid'])
        if item is not None and d['startuid'] in nodes and  d['enduid'] in nodes:
            data = {
                'group':'edges',
                'id': d['uid'],
                'kind': d['kind'],
                'label': util.defaultItemLabel(item),
                'source': d['startuid'],
                'target': d['enduid'],
            }
            elements.append({'data': data})
        else:
            # UID is not longer in graph
            del edges[d['uid']]
            content_changed = True

    for d in list(boxes.values()):
        data = {
            'group':'nodes',
            'id': d['uid'],
            'kind': 'box',
            'label': d['name'],
            'bgcolor': d['bgcolor'],
        }
        if d['uid'] in used_boxes:
            parentuid = f"{d['uid']}-parent"
            data['parent'] = parentuid
            data2 = {
                'id': parentuid,
                'box': d['uid'],
                'bgcolor': d['bgcolor'],
                'label': '',
                'kind': 'boxparent',
            }
            elements.append({'data': data2, 'selectable': False})
        p = d.get('pos', (0.0,0.0))
        elements.append({'data': data, 'position': {'x': p[0], 'y': p[1]}, 'selectable': False})

    if content_changed:
        current_space['nodes'] = nodes
        current_space['edges'] = edges
        current_space['boxes'] = boxes
        logging.info("Saving updates to space")
        current_space.save()

    context = {
        "request": request,
        "elements": json.dumps(elements),
        "pan": current_space.get('pan', {'x':0.0, 'y':0.0}),
        "zoom": current_space.get('zoom', 1.0),
        "spaceuid": current_space['uid'],
        "spacename": current_space['name'],
        "space": current_space,
        "spaces": spaces,
        "stats": G.stats,
        "dbname": G.dbname,
        "theme": user.get('theme','dark'),
        "runlayout": runlayout,
    }
    return templates.TemplateResponse("root.html", context)



@requires('authenticated', redirect='login')
async def detail(request):
    form = await request.form()
    ids = form['selected'].split(',')

    # Grab list of items if in DB
    G = request.app.state.G

    space = G.getuid(form['spaceuid'])

    items = []
    for id in ids:
        n = G.getuid(id)
        if n is not None:
            util.enhanceItem(n)
            for i in n['_neighbourhood']:
                if i.node['uid'] in space['nodes'] or i.node['uid'] in space['edges']:
                    i.present=True
            items.append(n)
        else:
            logging.warning(f'Item {id} not in DB')

    context = {
        "request": request,
        "items": items,
        "spaceuid": space['uid'],
    }
    template = "detail.html"
    return templates.TemplateResponse(template, context)


@requires('authenticated', redirect='login')
async def listView(request):
    """
    A stream of items view
    """
    G = request.app.state.G
    # Get user and requested space
    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                   email=request.user.username).one

    form = await request.form()
    # space_name = form['spacename']
    # G = request.app.state.G

    error = None

    items = []
    query = form.get('query','so:created ki:Document ')

    so = re.search(r'so:(\w+)', query)
    if so:
        order = so.group(1)
        query = re.sub(r'so:(\w+)','',query).strip()
    else:
        order = "year"

    orders = {
        'year':'json_extract(n.data,"$.date[0]") DESC',
        'ryear':'json_extract(n.data,"$.date[0]") ASC',
        'created':'n.data.ctime DESC',
        'rcreated':'n.data.ctime ASC',
        'modified':'n.data.mtime DESC',
        'rmodified':'n.data.mtime ASC',
        'rating':'n.data.rating DESC',
        'rrating':'n.data.rating ASC',
        }

    so = re.search(r'ra:(\d+)', query)
    if so:
        rating = so.group(1)
        query = re.sub(r'ra:(\d+)','',query).strip()
    else:
        rating=''


    try:
        ORDER = orders[order]

        if len(query.strip())==0:
            # nodes = G.fetch("(n)", ORDER=ORDER, LIMIT=100)
            nodes = G.fetch("(n)", ORDER=ORDER)
        else:
            # nodes = G.fetch("(n)", n_fts=query, ORDER=ORDER, LIMIT=100)
            nodes = G.fetch("(n)", n_fts=query, ORDER=ORDER)
    except Exception as x:
        logging.error(x)
        error = str(x)
        nodes = []

    if len(rating)>0:
        nodes = [n for n in nodes if str(n.get('rating',0)) in rating]
    # limit in python so rating filter works
    nodes = nodes[:50]
    # TODO also remove Space and User kinds

    for n in nodes:
        util.enhanceItem(n)
        n['_icon'] = ook.getIcon(n)

    context = {
        "request": request,
        "items": nodes,
        "error": error,
        "query": f"so:{order} {query}",
        "stats": G.stats,
        "dbname": G.dbname,
        "theme": user.get('theme','dark'),
    }
    return templates.TemplateResponse("list_view.html", context)


@requires('authenticated', redirect='login')
async def setRating(request):

    form = await request.form()
    uid = form['uid']
    rating = int(form['rating'])

    G = request.app.state.G
    doc = G.getuid(uid)
    if doc is not None:
        doc['rating'] = rating
        doc.save()

    context = {"request": request, 'rating':rating, 'uid':uid}
    return templates.TemplateResponse("document_rating.html", context)

@requires('authenticated', redirect='login')
async def positionUpdate(request):

    form = await request.form()
    data = json.loads(form['data'])

    logging.debug('position update: %s', str(data))

    G = request.app.state.G
    space = G.getuid(data['spaceuid'])

    nodes = space['nodes']
    for d in data.get('nodes', []):
        if d['uid'] in nodes:
            nodes[d['uid']]['pos'] = (d['x'], d['y'])
    # This will tag the nodes as changing
    space['nodes'] = nodes

    boxes = space.get('boxes',{})
    for d in data.get('nodes', []):
        if d['uid'] in boxes:
            boxes[d['uid']]['pos'] = (d['x'], d['y'])
    # This will tag the boxes as changing
    space['boxes'] = boxes

    if 'pan' in data:
        space['pan'] = data['pan']
    if 'zoom' in data:
        space['zoom'] = data['zoom']
    space.save()

    return Response()

@requires('authenticated', redirect='login')
async def spaceControlView(request):

    space_name = request.path_params.get('spacename','')
    G = request.app.state.G

    space = getSpace(G, request.user.username, space_name)
    # TODO check authorisation

    context = {
        "request": request,
        "spacename": space['name'],
        "spaceuid": space['uid'],
    }
    return templates.TemplateResponse("space_view.html", context)

@requires('authenticated', redirect='login')
async def spaceControlNewName(request):

    uid = request.path_params.get('spaceuid','')

    # TODO check authorisation

    context = {
        "request": request,
        "spaceuid": uid,
    }
    return templates.TemplateResponse("space_edit.html", context)

@requires('authenticated', redirect='login')
async def spaceControlCreate(request):

    G = request.app.state.G

    form = await request.form()
    new_name = form['name']
    space_id = form['spaceuid']
    # TODO check authorisation
    # TODO error returns and feedback


    # TODO Check name is not duplicate
    new_space = G.Node('Space')
    if space_id != '':
        # Duplicate given space
        old_space = G.getuid(space_id)
        new_space['nodes'] = old_space['nodes'].copy()
        new_space['edges'] = old_space['edges'].copy()
        new_space['boxes'] = old_space.get('boxes',{}).copy()
    else:
        # Create new space
        new_space['nodes'] = dict()
        new_space['edges'] = dict()
        new_space['boxes'] = dict()

    # Get user
    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                   email=request.user.username).one

    assert user is not None

    new_space['name'] = new_name
    new_space.save()
    G.Edge(user, 'Has', new_space).save()

    response = Response()
    response.headers['HX-Redirect'] = '/space/'+new_name
    return response


@requires('authenticated', redirect='login')
async def spaceControlDelete(request):
    G = request.app.state.G
    uid = request.path_params.get('spaceuid','')

    space = G.getuid(uid)
    space.delete(disconnect=True)

    response = Response()
    response.headers['HX-Redirect'] = '/space/'
    return response

@requires('authenticated', redirect='login')
async def spaceHideItems(request):
    '''
    Remove items and connected edges from space
    Expects form with json 'data' field with:
    - spaceuid: the uid of the space
    - items: list of uids for items to hide
    '''
    G = request.app.state.G
    form = await request.form()
    data = json.loads(form['data'])
    spaceuid = data['spaceuid']
    items = data['items']

    space = G.getuid(spaceuid)
    nodes = space['nodes']
    edges = space['edges']
    changed = False
    for uid in items:
        # remove item from space and all edges
        for item in list(nodes.values()):
            if item['uid']==uid:
                del nodes[item['uid']]
                changed = True
        for item in list(edges.values()):
            if item['uid']==uid or item.get('startuid')==uid or item.get('enduid')==uid:
                del edges[item['uid']]
                changed = True

    if changed:
        space['nodes'] = nodes
        space['edges'] = edges
        space.save()

    return Response()

@requires('authenticated', redirect='login')
async def spaceToggleItem(request):
    '''
    Toggle item and connected edges from space
    Expects form with fields:
    - spaceuid: the uid of the space
    - item: uid of item
    '''
    G = request.app.state.G
    form = await request.form()
    spaceuid = form['spaceuid']
    uid = form['item']

    space = G.getuid(spaceuid)
    nodes = space['nodes']
    edges = space['edges']

    changed = False
    if uid in nodes:
        # Remove item and edges
        print('Remove item node')
        pass
    elif uid in edges:
        print('Remove item edge')
        pass
    else:
        # Add item and edge? Which edge?
        print('Add item')
        pass

    # Update space content
    if changed:
        space['nodes'] = nodes
        space['edges'] = edges
        space.save()
        # TODO update graphs

    # TODO return updated button
    # actually if reselect it would update the detail
    return Response()

@requires('authenticated', redirect='login')
async def spaceBackground(request):

    G = request.app.state.G

    form = await request.form()
    url = form.get('url','')
    scale = float(form.get('scale', 1.0))
    opacity = float(form.get('opacity',1.0))
    space_id = form['spaceuid']

    space = G.getuid(space_id)

    if space is not None:
        if url=='':
            # Remove background
            for key in ['bgurl', 'bgscale', 'bgopacity']:
                if key in space:
                    del space[key]
        else:
            # Set background parameters
            space['bgurl'] = url
            space['bgscale'] = scale
            space['bgopacity'] = opacity

        space.save()

    response = Response()
    response.headers['HX-Refresh'] = 'true'
    return response

@requires('authenticated', redirect='login')
async def spaceSettings(request):

    G = request.app.state.G

    form = await request.form()
    space_id = form['spaceuid']

    space = G.getuid(space_id)

    if space is not None:
        # TODO this is to reverse bad decision
        if 'showrest' in space:
            del space['showrest']

        if 'showcite' in form:
            space['showcite'] = True
        else:
            if 'showcite' in space:
                del space['showcite']

        if 'showgroup' in form:
            space['showgroup'] = True
        else:
            if 'showgroup' in space:
                del space['showgroup']

        space.save()

    response = Response()
    return response

@requires('authenticated', redirect='login')
async def ItemList(request):

    form = await request.form()
    space_name = form['spacename']
    G = request.app.state.G

    space = getSpace(G, request.user.username, space_name)

    error = None

    items = []
    if 'current' in form:
        # Find all the documents that are in the space
        for item in space['nodes'].values():
            node = G.getuid(item['uid'])
            if node is not None:
                node['_selected'] = True
                items.append(node)
    else:
        query = form['query']
        if len(query.strip())==0:
            # Get a list of recently changed documents
            nodes, edges = ook.getRecentDocuments(G, include_groups=False)
        else:
            # Perform query and order by last changed
            try:
                nodes = G.fetch("(n)", n_fts=query, ORDER='n.data.ctime DESC', LIMIT=200)
            except apsw.SQLError as x:
                logging.error(x)
                error = str(x)
                nodes = []

        for node in nodes:
            node['_selected'] = node['uid'] in space['nodes']
            items.append(node)

    for item in items:
        item['_icon'] = ook.getIcon(item)

    context = {
        "request": request,
        "items": items,
        "error": error,
    }
    return templates.TemplateResponse("item_list.html", context)

@requires('authenticated', redirect='login')
async def ItemListChange(request):

    G = request.app.state.G
    form = await request.form()

    space_name = form['spacename']
    space = getSpace(G, request.user.username, space_name)

    # A little awkward the way checkboxes work, as off-checkboxes are not sent. So ...
    # 'uid' contains changed item uid
    # if form contain 'on' it was toggled on, otherwise toggled off.
    uid = form['uid']
    # Item list only deals with nodes
    nodes = space['nodes']
    edges = space['edges']
    if 'on' in form:
        # Add item to space
        item = G.getuid(uid)
        if item['uid'] not in nodes:
            d = {'uid':item['uid'], 'kind':item['kind']}
            d['pos'] = (
                random.uniform(-initial_spread, initial_spread),
                random.uniform(-initial_spread, initial_spread)
                )
            nodes[d['uid']] = d
            space['nodes'] = nodes
            space.save()

    else:
        # remove item from space
        for item in list(nodes.values()):
            if item['uid']==uid:
                del nodes[item['uid']]
        # remove connected edges
        for item in list(edges.values()):
            if item['startuid']==uid or  item['enduid']==uid:
                del edges[item['uid']]
        space['nodes'] = nodes
        space['edges'] = edges
        space.save()

    return Response()

@requires('authenticated', redirect='login')
async def spaceManage(request):
    '''
    Show dialog to manage space items
    '''
    G = request.app.state.G
    space_uid = request.path_params.get('spaceuid',None)

    space = G.getuid(space_uid)

    context = {
        "request": request,
        "spaceuid": space_uid,
        "spacename": space['name'],
    }
    return templates.TemplateResponse("space_manage.html", context)


@requires('authenticated', redirect='login')
async def spaceManageClose(request):
    '''
    Close dialog
    '''
    G = request.app.state.G
    space_uid = request.path_params.get('spaceuid',None)

    space = G.getuid(space_uid)

    # refresh space
    response = Response()
    response.headers['HX-Redirect'] = '/space/'+space['name']
    return response

@requires('authenticated', redirect='login')
async def itemBulkEdit(request):
    '''
    Show dialog to edit key-value data in item
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    if item['kind'] == 'Document':
        isdoc = True
    else:
        isdoc = False

    if request.method == 'GET':
        # Return items content for editing
        itemcontent = parsing.unparse(item)

        context = {
            "request": request,
            "uid": uid,
            "isdoc": isdoc,
            "itemcontent": itemcontent,
        }

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        response = Response()
        response.headers['HX-Refresh'] = 'true'
        return response

    elif request.method == 'PATCH':
        # Update item (or return error)
        form = await request.form()
        itemcontent = form['itemcontent']

        try:
            params = parsing.parse(itemcontent)
        except ValidationError as error:
            # TODO catch parsing.EditValidateError e.g. if kind is missing
            errorlist = []
            for e in error.errors():
                errorlist.append(str(e['loc'])+": "+e['msg'])
            errortxt = ', '.join(errorlist)
            feedback_type = 'alert-warning'
            feedback = errortxt
            context = {
                "request": request,
                "uid": uid,
                "isdoc": isdoc,
                "itemcontent": itemcontent,
                "feedback": feedback,
                "feedback_type": feedback_type,
            }
            return templates.TemplateResponse("bulk_edit.html", context)


        datakeys = list(item.data.keys())
        added = []
        changed = []
        deleted = []
        for key in datakeys:
            if key in parsing.skipfields or key.startswith('var_'):
                continue
            elif key not in params:
                deleted.append(key)
                del item.data[key]
            elif item[key]!=params[key]:
                changed.append(key)
                item[key]=params[key]

        for key in params.keys():
            if key not in datakeys:
                item[key] = params[key]
                added.append(key)

        feedback = []
        if len(added)>0:
            feedback.append('Added: [{}]'.format(', '.join(added)))
        if len(changed)>0:
            feedback.append('Changed: [{}]'.format(', '.join(changed)))
        if len(deleted)>0:
            feedback.append('Deleted: [{}]'.format(', '.join(deleted)))

        if 'extract' in form:
            # lookup metadata for item
            status = ook.reextractIdsFromFile(item)
            logging.info(str(status))
            feedback.append('Extracted text and meta ids.')

        if 'fetch' in form:
            # lookup metadata for item
            status = ook.fetchMeta(item, save=True)
            logging.info(str(status))
            feedback.append('Fetched Metadata.')

        if 'link' in form:
            ook.linkOrCreatePeople(item)
            ook.linkOrCreateSource(item)
            feedback.append('Relinked people and sources.')

        if item['kind'] == "Document":
            item['citekey']=ook.makeCitekey(item)

        item.save()
        itemcontent = parsing.unparse(item)


        if len(feedback)==0:
            feedback = "No changes"
        else:
            feedback = ' '.join(feedback)

        feedback_type = 'alert-success'
        feedback = feedback
        item.save()


        context = {
            "request": request,
            "uid": uid,
            "isdoc": isdoc,
            "feedback": feedback,
            "feedback_type": feedback_type,
            "itemcontent": itemcontent,
        }


    return templates.TemplateResponse("bulk_edit.html", context)

@requires('authenticated', redirect='login')
async def itemDelete(request):
    '''
    Show dialog to verify deletion actions
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)
    actions = ook.deleteActions(item)

    # TODO this assumes the actions remain unchanged between calls
    if request.method == 'GET':
        # Get actions to be taken for delete
        context = {
            "request": request,
            "item": item,
            "actions": actions,
        }

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        response = Response()
        form = await request.form()
        if form.get('action') == 'delete':
            ook.doDeleteActions(actions)
            response.headers['HX-Refresh'] = 'true'

        # Cancel just closes the dialog
        return response

    return templates.TemplateResponse("item_delete.html", context)

@requires('authenticated', redirect='login')
async def itemAddFile(request):
    '''
    Show dialog to attach a new file to this document
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)
    feedback = None

    if request.method == 'GET':
        # Return form
        context = {
            "request": request,
            "item": item,
        }
        return templates.TemplateResponse("add_file.html", context)

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        response = Response()
        # response.headers['HX-Refresh'] = 'true'
        return response

    elif request.method == 'PUT':
        # Update item (or return error)
        form = await request.form()
        if 'file' in form:
            # print(form['file'].filename, form['file'].size)
            # Save to temporary location

            suffix = Path(form['file'].filename).suffix
            with tempfile.NamedTemporaryFile(suffix=suffix) as fp:
                fp.write(await form['file'].read())
                apath = Path(fp.name)

                result = ook.addFile(G, apath)

                if result['status'] == 'error':
                    feedback = 'got error on adding file: %s"'%result['error']
                elif result['status'] == 'exists':
                    feedback = 'The file is already in the database'
                else:
                    fnode = result['node']
                    fnode['role'] = 'Suplemental'

                    result = ook.fileInspection(fnode)
                    ook.copyUserKeys(result.get('data',{}), fnode)
                    fnode.save()

                    order = 0
                    for e in item.outE('e.kind = "Attached"'):
                        order = max(order, e.get('order',0))

                    G.Edge(item,'Attached',fnode, order=order+1).save()

                    logging.info("Attached file")

        if feedback is None:
            response = Response()
            return response
        else:
            context = {
                "request": request,
                "item": item,
                "feedback": feedback,
            }
        return templates.TemplateResponse("add_file.html", context)


@requires('authenticated', redirect='login')
async def citationsEdit(request):
    '''
    Show dialog to edit citations from this item
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    if request.method == 'GET':
        # Return items content for editing
        citations = item.get('citations','')

        context = {
            "request": request,
            "item": item,
            "citations": citations,
        }

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        response = Response()
        response.headers['HX-Refresh'] = 'true'
        return response

    elif request.method == 'PATCH':
        # Update item (or return error)
        form = await request.form()
        citations = form['citations']

        if 'clean' in form:
            citations = ook.cleanCitations(citations)
        else:
            item['citations'] = citations
            item.save()
            # TODO this kills the edges (they are removed from the graph and not readded)
            # TODO make relinkCitations reuse edges if they exist
            ook.relinkCitations(item)

        context = {
            "request": request,
            "item": item,
            "citations": citations,
        }

    return templates.TemplateResponse("citations_edit.html", context)

@requires('authenticated', redirect='login')
async def annotateEdit(request):
    '''
    Show dialog to set annotation copy
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    if request.method == 'GET':
        # Get list of all current annotation folders
        context = {
            "request": request,
            "item": item,
        }

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        response = Response()
        # response.headers['HX-Refresh'] = 'true'
        return response

    elif request.method == 'PATCH':
        # Update item (or return error)
        form = await request.form()
        if 'folder' in form:
            folder = form['folder']
            item_annotate = item.get('annotate', None)

            if folder == item_annotate:
                # i.e. button of existing folder clicked
                logging.info(f'remove annotate from "{item_annotate}"')
                del item['annotate']
                item.save()
                files.pullAnnotated(item)
            elif item_annotate is None:
                logging.info(f'new annotate to "{folder}"')
                item['annotate'] = folder
                item.save()
                files.pushAnnotated(item)
            else:
                logging.info(f'annotate changed from "{item_annotate}" to "{folder}"')
                files.pullAnnotated(item)
                item['annotate'] = folder
                item.save()
                files.pushAnnotated(item)

        context = {
            "request": request,
            "item": item,
        }

    return templates.TemplateResponse("annotate_edit.html", context)

@requires('authenticated', redirect='login')
async def annotateFolders(request):
    '''
    Return list of annotation folders matching filter
    '''

    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    form = await request.form()
    filt = form.get('filter','')

    annots = G.fetch('[n:Document]', WHERE='n.data.annotate IS NOT NULL')
    folders = set()
    for an in annots:
        folders.add(an['annotate'])

    existing = item.get('annotate')
    if existing is not None:
        exclude = [existing]
    else:
        exclude = []

    filtered_folders = util.inclusionFilter(filt, folders, exclude)
    filtered_folders.sort()

    if len(filt)>0 and filt not in folders:
        new = filt
    else:
        new = None

    context = {
        "request": request,
        "item": item,
        "existing": existing,
        "filteredfolders": filtered_folders,
        "new": new,
    }

    return templates.TemplateResponse("annotate_folders.html", context)


@requires('authenticated', redirect='login')
async def groupsEdit(request):
    '''
    Show dialog to set an items group
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    if request.method == 'GET':
        context = {
            "request": request,
            "item": item,
        }

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        response = Response()
        response.headers['HX-Refresh'] = 'true'
        return response

    elif request.method == 'PATCH':
        # Update item (or return error)
        form = await request.form()
        if 'group' in form:
            group_name = form['group']
            existing_groups = item.outN('n.kind == "Group"')

            linked = None
            for g in existing_groups:
                if g['name'] == group_name:
                    linked = g
                    break

            if linked is not None:
                # Group existed and is being delinked
                logging.info(f'remove group "{group_name}" from {item["uid"]}')
                es = item.outE('e.enduid == :enduid', enduid=linked['uid'])
                if es is not None:
                    es.delete()
            else:
                existing_group = G.fetch('(n:Group)', WHERE='n.data.name = :name', name=group_name).one
                if existing_group is not None:
                    # Link to existing group
                    logging.info(f'Add link from {item["uid"]} to "{group_name}"')
                    G.Edge(item, "In", existing_group).save()
                else:
                    # Create new group and link
                    logging.info(f'new group "{group_name}"')
                    new_group = G.Node("Group", name=group_name).save()
                    G.Edge(item, "In", new_group).save()

        context = {
            "request": request,
            "item": item,
        }

    return templates.TemplateResponse("groups_edit.html", context)

@requires('authenticated', redirect='login')
async def getGroups(request):
    '''
    Return list of groups matching filter
    '''

    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    form = await request.form()
    filt = form.get('filter','')

    groups = G.fetch('[n:Group]')
    group_names = [g['name'] for g in groups]

    existing_groups = item.outN('n.kind == "Group"')
    existing_group_names = [g['name'] for g in existing_groups]

    filtered_groups = util.inclusionFilter(filt, group_names, existing_group_names)
    filtered_groups.sort()

    if len(filt)>0 and filt not in group_names:
        new = filt
    else:
        new = None

    context = {
        "request": request,
        "item": item,
        "existing_groups": existing_group_names,
        "filtered_groups": filtered_groups,
        "new": new,
    }

    return templates.TemplateResponse("group_list.html", context)


@requires('authenticated', redirect='login')
async def itemFeatures(request):
    '''
    Show dialog to get items features and exports
    '''
    G = request.app.state.G
    uid = request.path_params.get('uid', None)
    item = G.getuid(uid)

    plugins = {p.__class__.__name__:p for p in eek.getEeks("Item Info")}
    features = [(p.__class__.__name__, p.title) for p in plugins.values()]
    print(plugins, features)

    if request.method == 'GET':
        context = {
            "request": request,
            "item": item,
            "features": features,
        }

    elif request.method == 'POST':
        # Close the dialog and refresh the page
        form = await request.form()
        if 'feature' not in form:
            response = Response()
            return response

        feature = form.get('feature',  None)

        if feature in plugins:
            data = plugins[feature].run(item)
            context = {
                "request": request,
                "item": item,
                "data": data,
                "feature": feature,
                "features": features,
            }
        else:
            context = {
                "request": request,
                "item": item,
                "features": features,
            }

    return templates.TemplateResponse("item_features.html", context)

@requires('authenticated', redirect='login')
async def spaceBoxes(request):
    '''
    Show dialog to add ot edit Labels
    '''
    G = request.app.state.G
    space_uid = request.path_params.get('spaceuid', None)
    box_uid = request.path_params.get('boxuid', None)
    form = await request.form()
    space = G.getuid(space_uid)

    boxes = space.get('boxes',{})

    if request.method == 'GET':
        # Requesting editing form
        context = {
            "request": request,
            "spaceuid": space_uid,
            "spacename": space['name'],
        }
        if box_uid is not None and box_uid in boxes:
            context['boxuid'] = box_uid
            context['boxname'] = boxes[box_uid]['name']
            context['boxbg'] = boxes[box_uid].get('bgcolor', '#6F8BC8')

        return templates.TemplateResponse("space_box.html", context)

    else:
        boxname = form.get('boxname')
        if form.get('action') == 'save' and boxname is not None:
            if box_uid in boxes:
                # Edit existing
                boxes[box_uid]['name'] = boxname
                boxes[box_uid]['bgcolor'] = form.get('boxbg', '#6F8BC8')
            else:
                # Add new
                uid = graphydb.generateUUID()
                boxes[uid] = {
                    'uid':uid,
                    'name':boxname,
                    'bgcolor': form.get('boxbg', '#6F8BC8'),
                    'pos': (0.0, 0.0),
                }
            space['boxes'] = boxes
            space.save()

        else:
            # Cancel
            pass

        response = Response()
        response.headers['HX-Refresh'] = 'true'
        return response


@requires('authenticated', redirect='login')
async def boxItem(request):
    '''
    '''
    G = request.app.state.G
    space_uid = request.path_params.get('spaceuid', None)
    space = G.getuid(space_uid)

    form = await request.form()

    action = form.get('action')
    item_uid = form.get('item')
    box_uid = form.get('box')

    nodes = space['nodes']
    if action == "add" and item_uid in nodes and box_uid in space['boxes']:
        nodes[item_uid]['box'] = box_uid
        space['nodes'] = nodes
        space.save()
    elif action == "remove" and item_uid in nodes and 'box' in nodes[item_uid]:
        del nodes[item_uid]['box']
        space['nodes'] = nodes
        space.save()

    response = Response()
    return response


async def expand(request):

    node_uid = request.path_params.get('nodeuid', None)
    space_uid = request.path_params.get('spaceuid', None)

    G = request.app.state.G
    node = G.getuid(node_uid)
    space = G.getuid(space_uid)

    # TODO get space and append to that also.
    elements = []

    def addEdgeAndNode(e,n,elements,nodes,edges):
        '''
        Helper function to add edge and node
        '''
        # data of edge for cytoscape
        datum = {
            'id':e['uid'],
            'kind':e['kind'],
            'source':e['startuid'],
            'target':e['enduid'],
            'label': util.defaultItemLabel(e),
        }
        elements.append({'data':datum})
        # add edge to space
        if e['uid'] not in edges:
            edges[e['uid']] = {
                'uid': e['uid'],
                'kind': e['kind'],
                'startuid': e['startuid'],
                'enduid': e['enduid'],
            }

        # data of node for cytoscape
        datum = {
            'id':n['uid'],
            'kind':n['kind'],
            'label': util.defaultItemLabel(n),
        }
        elements.append({'data':datum})
        # add node to space
        if n['uid'] not in nodes:
            nodes[n['uid']] = {
                'kind': n['kind'],
                'uid': n['uid'],
                'pos': (
                    random.uniform(-initial_spread, initial_spread),
                    random.uniform(-initial_spread, initial_spread)
                    )
            }

    nodes = space['nodes']
    edges = space['edges']

    # expand all edges if not filtered
    showall = ('showgroup' not in space and 'showcite' not in space)

    for e in node.inE():
        if showall or ('showgroup' in space and e['kind'] == 'In') or ('showcite' in space and e['kind'] == 'Cite'):
            addEdgeAndNode(e, e.start, elements, nodes, edges)

    for e in node.outE():
        if showall or ('showgroup' in space and e['kind'] == 'In') or ('showcite' in space and e['kind'] == 'Cite'):
            addEdgeAndNode(e, e.end, elements, nodes, edges)

    space['nodes'] = nodes
    space['edges'] = edges
    space.save()

    return JSONResponse(elements)


@requires('authenticated', redirect='login')
async def serveFile(request):

    G = request.app.state.G

    uid = request.path_params['uid']
    # Sometimes the parameter will have a file ending eg djvu
    uid = uid.split('.')[0]

    item = G.getuid(uid)

    if item['kind'] == 'Document':
        fnode = item.outN('n.kind=="File"', ORDER='e.data.order').one
        name = item.get('citekey', 'Document')+".pdf"
    else:
        fnode = item
        name = 'Document.pdf'

    full_path = G.filepath(fnode)

    # TODO set CORS dynamically

    return FileResponse(
        path=full_path,
        headers={
            'Content-Disposition': 'filename="%s"' % name,
            'Cache-Control': 'no-cache',
            # 'Access-Control-Allow-Origin': 'http://localhost:8889',
        },
        media_type=fnode['mime_type'],
    )

def online():
    try:
        urllib.request.urlopen('http://www.adobe.com', timeout=1)
        return True
    except urllib.request.URLError as err:
        return False

@requires('authenticated', redirect='login')
async def viewFile(request):
    '''
    Serve up a PDF for annotation
    The supplied uid could be the Document, the pdf, or the annotated pdf
    Find or create the annotated pdf and serve that up
    '''
    G = request.app.state.G

    uid = request.path_params['uid']

    item = G.getuid(uid)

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
        raise Exception("UID %s is not annotatable "%uid)

    if 'annotate' in dnode:
        # Update from shared and potentially annottated version
        files.pullAnnotated(dnode, remove=False)

    user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                    email=request.user.username).one

    if 'djvu' in fnode.get('mime_type',''):
        name = dnode.get('citekey', 'Document')+".djvu"

        theme = user.get('theme','dark')
        if theme in ["dark","dracula","dim","forest","luxury","sunset"]:
            djvutheme = "dark"
        else:
            djvutheme = "light"

        context = {
            "request": request,
            "fileName": name,
            "citekey": dnode.get('citekey','???'),
            "duid": dnode['uid'],
            "dnode": dnode,
            "fuid": fnode['uid'],
            "dbname": G.dbname,
            "theme": theme,
            "djvutheme": djvutheme,
        }
        return templates.TemplateResponse("djvu.html", context)

    else:
        name = dnode.get('citekey', 'Document')+".pdf"

        APIKeys = {
            "localhost":"31f06deb7bdf42ddb058dfc36613230b",
            "zt1.entropy.energy":"7a3126ae84804275a04ed5ecc5f8e488",
            "ook.entropy.energy":"74e42ac702794d1fbb82f491c9848fa6",
            }
        APIKey = APIKeys.get(request.url.hostname,"")

        context = {
            "request": request,
            "fileName": name,
            "citekey": dnode.get('citekey','???'),
            "duid": dnode['uid'],
            "dnode": dnode,
            "fuid": fnode['uid'],
            "APIKey": APIKey,
            "dbname": G.dbname,
            "theme": user.get('theme','dark'),
        }

        if online() or APIKey=="":
            return templates.TemplateResponse("adobepdf.html", context)
        else:
            return templates.TemplateResponse("pdf.html", context)

@requires('authenticated', redirect='login')
async def PDFsave(request):

    form = await request.form()
    uid = form['file_uid']

    G = request.app.state.G
    fnode = G.getuid(uid)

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
    content = base64.b64decode(form['file_content'])
    fp.write(content)
    fp.close()

    ook.addFileStats(fnode, fpath)

    fnode.save()

    ook.updatePostEdit(fnode)

    dnode = ook.getDocumentFromNode(fnode)
    if 'annotate' in dnode:
        # Update from shared annottated version
        files.pushAnnotated(dnode)

    return Response()

@requires('authenticated', redirect='login')
async def setTheme(request):

    form = await request.form()
    if 'theme' in form:
        user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                       email=request.user.username).one
        user['theme'] = form['theme']
        user.save()

    return Response()



@requires('authenticated', redirect='login')
async def viewCitekey(request):
    '''
    Find reference by citekey
    - redirect to proper view if found
    - Display list of possible matches when duplicates
    - Display error if nothing matches
    '''
    G = request.app.state.G
    citekey = request.path_params['citekey']

    dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)
    mnodes = G.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey',citekey=citekey)

    user = G.fetch('(n:User)', WHERE='n.data.email = :email', email=request.user.username).one

    scratch = ook.getScratchSpace(user)
    scratch['edges'] = {}
    scratch['boxes'] = {}

    nodes = {}
    for n in dnodes:
        nodes[n['uid']] = {'uid':n['uid'], 'kind':n['kind']}

    for n in mnodes:
        nodes[n['uid']] = {'uid':n['uid'], 'kind':n['kind']}

    scratch['nodes'] = nodes
    scratch.save()

    response = RedirectResponse(url='/space/?layout', status_code=303)
    response.headers['HX-Replace-Url'] = '/space/'
    return response

# @requires('authenticated', redirect='login')
async def getDetail(request):

    G = request.app.state.G
    citekey = request.path_params['citekey']

    dnode = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey).one

    data = {'citekey':citekey, 'title':'Unknown', 'names':'', 'ref':'', 'year':0}
    if dnode is not None:
        data['title'] = dnode.get('title','')
        ref = ook.formatReference(dnode)
        data['ref']=ref.get('plain','')
        if 'author' in dnode:
            names = dnode['author']
        elif 'editor' in dnode:
            names = dnode['editor']
        else:
            names = []

        names2 = []
        for name in names:
            given = ' '.join([f[0] for f in name.get('given',[])])
            names2.append(f"{given} {name.get('family','')}")
        data['names'] = ', '.join(names2)

        data['year'] = dnode.get('date',[0])[0]
        data['citekey'] = dnode.get('citekey','???')

    return JSONResponse(data)


async def webdav(request):
    '''
    A WEBDAV server implementing a virtual filesystem
    '''
    if not request.user.is_authenticated:
        return Response(
                status_code = 401,
                headers = {
                    'WWW-Authenticate': 'Basic realm="WebDav Auth"',
                    },
                )
    G = request.app.state.G

    path = dav.DPath( request.path_params['path'] )

    # For debugging
    # print('-'*30)
    # print(request.path_params['path'])
    # print('* METHOD:', request.method, ' PATH:', path)
    # print('* HEADERS:', request.headers)

    try:
        if request.method=='OPTIONS':
            response = Response(
                status_code = 200,
                headers = {
                    # 'Allow':'GET, HEAD, POST, PUT, OPTIONS, PROPFIND, LOCK, UNLOCK',
                    'Allow':'GET, HEAD, PUT, OPTIONS, PROPFIND, LOCK, UNLOCK',
                    # 'Allow':'GET, HEAD, OPTIONS, PROPFIND',
                    'Content-length':'0',
                    'X-Server-Copyright':'Ook',
                    'DAV':'1, 2',  # OSX Finder needs Ver 2, if Ver 1 it's read only
                    'MS-Author-Via': 'DAV',
                    },
                )
            return response

        elif request.method=='PROPFIND':
            depth = request.headers.get('depth', 'infinity')
            if depth == 'infinity':
                # 403 Forbidden - A server MAY reject PROPFIND requests on collections
                # with depth header of "Infinity", in which case it SHOULD use this
                # error with the precondition code 'propfind-finite-depth' inside the
                # error body
                response = Response(
                    status_code = 403, # Forbidden
                    media_type = "text/plain",
                    content = "propfind-finite-depth",
                    )
                return response

            body = await request.body()
            # print('* REQUEST:', body )
            props = dav.propsRequestParse(body)
            xml_string = dav.propsResponse(G, path, depth, props)

            response = Response(
                content = xml_string,
                media_type = 'application/xml; charset="utf-8"',
                status_code = 207,
                headers = {
                    'Content-length': str(len(xml_string)),
                    },
                )
            # print("* RESPONSE:", response.body)
            return response

        elif request.method=='GET':

            fresponse = GET_response(G, path)
            # print(fresponse.headers, fresponse.status_code, fresponse.send_header_only)
            return fresponse


        elif request.method=='HEAD':

            fresponse = GET_response(G, path)
            # fresponse.send_header_only = True
            # TODO HEAD response might be automatic in Starlette?
            return fresponse



        elif request.method=='LOCK':
            # pretend we've locked as not using locks yet
            body = await request.body()
            lock = dav.lockParse(body)
            lockid = str(uuid.uuid1())
            clientid = lock['owner']

            retstr = '<?xml version="1.0" encoding="UTF-8" ?>\n<D:prop xmlns:D="DAV:">\n<D:lockdiscovery>\n<D:activelock>\n<D:locktype><D:write/></D:locktype>\n<D:lockscope><D:exclusive/></D:lockscope>\n<D:depth>Infinity</D:depth>\n<D:owner>\n<D:href>'+clientid+'</D:href>\n</D:owner>\n<D:timeout>Infinite</D:timeout>\n<D:locktoken><D:href>opaquelocktoken:'+lockid+'</D:href></D:locktoken>\n</D:activelock>\n</D:lockdiscovery>\n</D:prop>\n'

            # print('* REQUEST:', body )
            # print('* RESPONSE:', retstr )

            return Response(
                content = retstr,
                media_type = 'application/xml; charset="utf-8"',
                status_code=201,
                headers = {
                    'Content-length':str(len(retstr)),
                    "Lock-Token":'<opaquelocktoken:'+lockid+'>',
                },
            )

        elif request.method=='UNLOCK':
            # pretend we've unlocked as not using locks yet
            return Response(
                status_code=204,
                headers = {'Content-length':'0'},
            )

        elif request.method=='PUT':
            if path[0] == 'Inbox':
                # Files being added, write to INBOX dir and let periodic import handle it.
                # TODO do we want to show th inbox files?

                # Don't trust the supplied name
                uniquename = graphydb.generateUUID()+Path(path[-1]).suffix
                fpath = G.inboxpath/uniquename
                logging.info("Adding file %s to %s", path[-1], fpath)
                content = await request.body()

                fp = fpath.open('wb')
                fp.write(content)
                fp.close()

                return Response(status_code=201)
            else:
                # Annotated files being saved
                fnode = dav.getFileNode(G, path)
                if fnode is None:
                    raise dav.DavNotFound()

                anode = fnode.outN('e.kind = "Annotated"').one
                if anode is None:
                    # Create new annotated file
                    logging.info("Creating new child annotated file")

                    fpath = G.filepath(fnode)
                    # First copy filenode under new uid
                    out = ook.addFile(G, fpath, allow_duplicates=True)
                    if out['status'] == 'error':
                        logging.warning("Unable to add annotation copy, error %s", out['error'])
                        raise DavNotFound()

                    anode = out['node']
                    G.Edge(fnode,'Annotated',anode).save()


                apath = G.filepath(anode)

                content = await request.body()

                fp = apath.open('wb')
                fp.write(content)
                fp.close()

                ook.addFileStats(anode, apath)
                anode.save()

                ook.updatePostEdit(anode)

                dnode = ook.getDocumentFromNode(fnode)
                if 'annotate' in dnode:
                    # Update from shared annottated version
                    files.pushAnnotated(dnode)

                    return Response(status_code=201)
                else:
                    return Response(status_code=403)

    except dav.DavNotFound:
        return Response(status_code=404)
    except dav.DavForbidden:
        return Response(status_code=403)
    except dav.DavError:
        return Response(status_code=500)
    # except:
    #     return Response(status_code=500)

def GET_response(G, path):
    '''
    Common method to both GET and HEAD
    '''
    fnode = dav.getFileNode(G, path)
    if fnode is None:
        raise dav.DavNotFound()

    # See if there is an annotated version
    annotated = fnode.outE('e.kind = "Annotated"').one
    if annotated is not None:
        fnode = annotated.end

    full_path = G.filepath(fnode)
    stat = full_path.stat()
    size = stat.st_size

    return FileResponse(
        path=full_path,
        media_type=fnode['mime_type'],
        filename=path.name,
    )

async def login(request):
    """
    Log in to server.

    Sets a cookie with session id and stores the session as allowed
    """

    if AUTOLOGINUSER is not None:
        user = G.fetch('(n:User)', WHERE='n.data.email = :email',
                       email=AUTOLOGINUSER).one
        if user is None:
            raise Exception(f"Auto-login user '{AUTOLOGINUSER}' not in database")
        next_url = request.query_params.get("next","/")
        # TODO can we save the parameters to the state?
        # e.g.  request.app.state.allowed[sessionid]
        # TODO how often does the session id change and how do we garbage collect
        sessionid = security.make_session_id()
        response = RedirectResponse(url=next_url, status_code=303)
        response.set_cookie(
            key='ook_token',
            value=sessionid,
            httponly=True,
            max_age=1800,
            expires=1800,
        )
        request.app.state.allowed[sessionid] = AUTOLOGINUSER
        # TODO need to make sure database has this user or raise exception
        return response

    async with request.form() as form:
        try:
            username = form['username']
            password = form['password']
            next_url = form.get('next', '/')

            # Verify user
            user = security.verifyUser(username, password, request.app.state.G)
            if user is None:
                raise AuthenticationError

            # Set cookie
            sessionid = security.make_session_id()
            response = RedirectResponse(url=next_url, status_code=303)
            response.set_cookie(
                key='ook_token',
                value=sessionid,
                httponly=True,
                max_age=1800,
                expires=1800,
            )
            request.app.state.allowed[sessionid] = user

            return response

        except (KeyError, AuthenticationError):
            # Get any 'next' parameter and store in form for post-authentication
            # TODO need to also add other parameters so space and list don't reset
            context = {"request": request, "next":request.query_params.get("next","/")}
            return templates.TemplateResponse("login.html", context)

async def logout(request):

    response = templates.TemplateResponse("logout.html", context={'request':request})

    if 'ook_token' in  request.cookies:
        sessionid = request.cookies['ook_token']
        if sessionid in request.app.state.allowed:
            del request.app.state.allowed[sessionid]
        response.delete_cookie(key='ook_token')

    return response


async def not_found(request: Request, exc: HTTPException):
    """
    Return an HTTP 404 page.
    """
    template = "404.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context, status_code=404)


async def server_error(request: Request, exc: HTTPException):
    """
    Return an HTTP 500 page.
    """
    template = "500.html"
    context = {"request": request}
    return templates.TemplateResponse(template, context, status_code=500)

exception_handlers = {
    404: not_found,
    500: server_error
}


routes = [
    Route("/", endpoint=root),
    Route("/login", endpoint=login, methods=["GET","POST"]),
    Route("/logout", endpoint=logout),
    Route("/space/", endpoint=spaceView, methods=["GET","POST"]),
    Route("/space/{space}", endpoint=spaceView),
    Route("/dav/{path:path}", endpoint=webdav, methods=["GET","HEAD", "POST", "PUT", "OPTIONS", "PROPFIND", "LOCK", "UNLOCK"],
          middleware=[Middleware(AuthenticationMiddleware, backend=security.BasicAuthBackend())] ),
    Route('/file/{uid}', endpoint=serveFile),
    Route('/view/{uid}', endpoint=viewFile),
    Route('/citekey/{citekey}', endpoint=viewCitekey),
    Route('/detail/{citekey}', endpoint=getDetail),
    Route('/list/', endpoint=listView, methods=["GET", "POST"]),
    Route('/x/detail', detail, methods=["GET","POST"]),
    Route('/x/expand/{spaceuid}/{nodeuid}', expand, methods=["GET"]),
    Route('/x/position', positionUpdate, methods=["POST"]),
    Route('/x/space/view/', spaceControlView, methods=["GET"]),
    Route('/x/space/view/{spacename}', spaceControlView, methods=["GET"]),
    Route('/x/space/new/{spaceuid}', spaceControlNewName, methods=["GET"]),
    Route('/x/space/new/', spaceControlNewName, methods=["GET"]),
    Route('/x/space/create', spaceControlCreate, methods=["POST"]),
    Route('/x/space/delete/{spaceuid}', spaceControlDelete, methods=["DELETE"]),
    Route('/x/space/hide', spaceHideItems, methods=["POST"]),
    Route('/x/space/toggle', spaceToggleItem, methods=["POST"]),
    Route('/x/space/manage/{spaceuid}', spaceManage, methods=["GET"]),
    Route('/x/space/manage/{spaceuid}/close', spaceManageClose, methods=["GET"]),
    Route('/x/space/{spaceuid}/boxitem', boxItem, methods=["POST"]),
    Route('/x/space/{spaceuid}/box', spaceBoxes, methods=["GET","POST"]),
    Route('/x/space/{spaceuid}/box/{boxuid}', spaceBoxes, methods=["GET","POST","PATCH"]),
    Route('/x/space/background', spaceBackground, methods=["POST"]),
    Route('/x/space/settings', spaceSettings, methods=["POST"]),
    Route('/x/items/change', ItemListChange, methods=["POST"]),
    Route('/x/items/', ItemList, methods=["POST"]),
    Route('/x/rating', setRating, methods=["GET","POST"]),
    Route('/x/items/edit/{uid}', itemBulkEdit, methods=["GET", "PATCH", "POST"]),
    Route('/x/items/citations/{uid}', citationsEdit, methods=["GET", "PATCH", "POST"]),
    Route('/x/items/annotate/{uid}/folders', annotateFolders, methods=["POST"]),
    Route('/x/items/annotate/{uid}', annotateEdit, methods=["GET", "PATCH", "POST"]),
    Route('/x/items/groups/{uid}/groups', getGroups, methods=["POST"]),
    Route('/x/items/groups/{uid}', groupsEdit, methods=["GET", "PATCH", "POST"]),
    Route('/x/items/delete/{uid}', itemDelete, methods=["GET", "POST"]),
    Route('/x/items/addfile/{uid}', itemAddFile, methods=["GET", "PUT", "POST"]),
    Route('/x/items/features/{uid}', itemFeatures, methods=["GET", "POST"]),
    Route('/x/pdf/save', endpoint=PDFsave, methods=["POST"]),
    Route('/x/theme', setTheme, methods=["POST"]),
    Mount('/static', app=StaticFiles(directory='static'), name='static'),
]

middleware = [
    Middleware(AuthenticationMiddleware, backend=security.CookieAuthBackend()),
    Middleware(HTTPSRedirectMiddleware),
]

async def backgroundTasks(G):
    '''
    Periodically run background tasks in import docs and sync annotations
    '''
    while True:
        try:
            await asyncio.sleep(20)
            logging.info("Background tasks running...")
            # logging.info("    Sync annotations...")
            await files.syncAnnotations(G)
            # logging.info("    Scan inbox...")
            await files.scanInbox(G)
            # logging.info("    Generate bibfile...")
            if BIBFILE is not None:
                await files.generate_bibfile(G, BIBFILE)
        except Exception as x:
            # Id a background process fails it should not derail the rest
            logging.error(x)
            pass

async def startBackground():
    '''
    Create the recuring background tasks
    '''
    G = app.state.G
    asyncio.create_task(backgroundTasks(G))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run Ook reference manager')

    parser.add_argument("dbfile", nargs='?',  help='DB file')
    parser.add_argument("-v",  action='store_true', help="be verbose")

    args = parser.parse_args()

    dbdirpath = Path(args.dbfile).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exist')

    G = ook.OokGraph((dbdirpath/"graph.db").as_posix())

    # since we are off by a sub-dir
    G.ookeekdir = G.ookeekdir.parent.parent/"eeks"
    eek.collectEeks(G.ookeekdir)

    app = Starlette(debug=True,
                    routes=routes,
                    middleware=middleware,
                    exception_handlers=exception_handlers,
                    on_startup=[startBackground],
                    )
    app.state.allowed={}

    app.state.G = G

    # uvicorn.run(app, host='0.0.0.0', port=8888)
    # uvicorn.run(app, host='0.0.0.0', port=8888, ssl_keyfile="localhost.key", ssl_certfile="localhost.crt")
    uvicorn.run(app, host='0.0.0.0', port=8888, ssl_keyfile="zt1_entropy_energy.key", ssl_certfile="zt1_entropy_energy.crt")
    # create self-signed certificate with
    # openssl req -x509 -sha256 -nodes -newkey rsa:2048 -days 365 -keyout localhost.key -out localhost.crt

    # see also https://stackoverflow.com/questions/66051867/starlettes-url-for-doesnt-create-links-with-https-scheme-behind-nginx-via-uvi
    # for running begind reverse proxy
