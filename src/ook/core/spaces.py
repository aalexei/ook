'''
Spaces: a user's saved views onto part of the graph.

A Space node holds
- name
- nodes: {uid: {'uid', 'kind', 'pos': [x, y], 'box'?: box uid}}
- edges: {uid: {'uid', 'kind', 'startuid', 'enduid'}}
- boxes: {uid: {'uid', 'name', 'bgcolor', 'pos': [x, y]}}
- optional: pan {'x', 'y'}, zoom, background: bgimage (uploaded Image uid) or bgurl, with bgscale/bgopacity
- scratch: True on the user's scratch space

Spaces are linked User -Has-> Space. Every user has exactly one scratch space: a quick
temporary space whose contents can be replaced programmatically. It can't be deleted;
renaming it moves its contents to a new named space and empties it.
'''
import copy
import contextlib
import functools
import inspect
import random
from .exceptions import ResourceNotFoundException, ValidationException
from ..storage import graphydb

# Spread when randomly placing new content
INITIAL_SPREAD = 50
DEFAULT_BOX_COLOR = '#6F8BC8'
# Node opacity by document rating
RATING_OPACITY = {5:1.0, 4:0.95, 3:0.8, 2:0.7, 1:0.75, 0:0.5}

def _random_pos():
    return [random.uniform(-INITIAL_SPREAD, INITIAL_SPREAD),
            random.uniform(-INITIAL_SPREAD, INITIAL_SPREAD)]

def _save(space, *keys):
    '''
    Save after in-place changes to nested data: reassigning marks the keys changed and updates mtime
    '''
    for key in keys:
        space[key] = space.get(key, {})
    space.save()

@contextlib.contextmanager
def _editing(space):
    '''
    Change a space inside a write transaction, re-reading it first so changes made
    by other requests since it was loaded aren't overwritten
    '''
    with space.graph.transaction():
        space.renew()
        yield space

def _edits(func):
    '''
    Decorator: run a function that changes its `space` argument inside _editing(space)
    '''
    signature = inspect.signature(func)
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        space = signature.bind(*args, **kwargs).arguments['space']
        with _editing(space):
            return func(*args, **kwargs)
    return wrapper

#
# Scratch space
#
SCRATCH_NAME = 'Scratch'
# Keys holding a space's contents and view, moved when the scratch space is renamed
CONTENT_KEYS = ('nodes', 'edges', 'boxes')
VIEW_KEYS = ('pan', 'zoom', 'bgurl', 'bgimage', 'bgscale', 'bgopacity')

def is_scratch(space):
    return bool(space.get('scratch', False))

def scratch_space(user):
    '''
    The user's scratch space, making sure there is exactly one.

    - converts a scratch space from older libraries (marked by name '')
    - creates one if missing
    - if there are several, keeps the oldest and turns the rest into named spaces (nothing is lost)
    '''
    def state():
        owned = user.outN('n.kind = "Space"')
        legacy = [s for s in owned if s.get('name') == '' and not is_scratch(s)]
        scratches = sorted((s for s in owned if is_scratch(s)), key=lambda s: s['ctime'])
        return legacy, scratches

    # Usual case, checked without taking the write lock
    legacy, scratches = state()
    if not legacy and len(scratches) == 1:
        return scratches[0]

    with user.graph.transaction():
        # check again: another request may have just fixed it
        legacy, scratches = state()
        for space in legacy:
            space['scratch'] = True
            space['name'] = SCRATCH_NAME
            space.save()
        scratches = sorted(scratches + legacy, key=lambda s: s['ctime'])

        if not scratches:
            scratch = user.graph.Node('Space', name=SCRATCH_NAME, scratch=True, nodes={}, edges={}, boxes={})
            scratch.save()
            user.graph.Edge(user, 'Has', scratch).save()
            return scratch

        for extra in scratches[1:]:
            del extra['scratch']
            extra['name'] = _unused_name(user, 'Old Scratch')
            extra.save()
        return scratches[0]

def ensure_scratch_spaces(G):
    '''
    Give every user exactly one scratch space (also converts older libraries)
    '''
    for user in G.fetch('(n:User)'):
        scratch_space(user)

def _named_spaces(user):
    return [s for s in user.outN('n.kind = "Space"') if not is_scratch(s)]

def _unused_name(user, base):
    names = {s['name'] for s in _named_spaces(user)}
    name, i = base, 1
    while name in names:
        i += 1
        name = f"{base} {i}"
    return name

#
# Finding spaces
#
def user_spaces(user):
    '''
    The user's spaces: scratch space first, then by name.
    Older libraries can have duplicate names; the oldest space comes first so it is the one found by name.
    '''
    scratch = scratch_space(user)
    return [scratch] + sorted(_named_spaces(user), key=lambda s: (s['name'].lower(), s['ctime']))

def space_by_name(user, name):
    '''
    A named (not scratch) space
    '''
    for space in user_spaces(user)[1:]:
        if space['name'] == name:
            return space
    raise ResourceNotFoundException(f"No space '{name}'")

def owned_space(G, user, spaceuid):
    '''
    The space with spaceuid, provided it belongs to user
    '''
    space = G.getuid(spaceuid)
    if space is None or space['kind'] != 'Space' or user['uid'] not in space.inN('e.kind="Has"'):
        raise ResourceNotFoundException("No such space")
    return space

#
# Creating and deleting
#
def _checked_name(user, name, current=None):
    '''
    Validate a name for a named space, return it stripped. current: the space being renamed.
    '''
    name = name.strip()
    if name == '':
        raise ValidationException("Space name must not be empty")
    if '/' in name:
        raise ValidationException("Space name must not contain '/'")
    if name.casefold() == SCRATCH_NAME.casefold():
        raise ValidationException(f"'{SCRATCH_NAME}' is reserved for the scratch space")
    if any(s['name'] == name and (current is None or s['uid'] != current['uid'])
           for s in _named_spaces(user)):
        raise ValidationException(f"Space '{name}' already exists")
    return name

def create_space(G, user, name, copy_from=None):
    '''
    Create a named space for user, optionally copying the contents of another space
    '''
    with G.transaction():
        # check the name and create in one transaction so two requests can't both take a name
        name = _checked_name(user, name)
        content = {key: copy.deepcopy(copy_from.get(key, {})) if copy_from is not None else {}
                   for key in CONTENT_KEYS}
        space = G.Node('Space', name=name, **content)
        space.save()
        G.Edge(user, 'Has', space).save()
    return space

@_edits
def rename_space(G, user, space, name):
    '''
    Rename a named space. Renaming the scratch space moves its contents and view
    to a new named space and empties the scratch space. Return the renamed space.
    '''
    name = _checked_name(user, name, current=space)
    if not is_scratch(space):
        space['name'] = name
        space.save()
        return space

    new = create_space(G, user, name, copy_from=space)
    for key in VIEW_KEYS:
        if key in space:
            new[key] = copy.deepcopy(space[key])
            del space[key]
    new.save()
    for key in CONTENT_KEYS:
        space[key] = {}
    space.save()
    return new

@_edits
def delete_space(space):
    if is_scratch(space):
        raise ValidationException("The scratch space can't be deleted")
    space.delete(disconnect=True)

#
# Content
#
@_edits
def set_items(G, space, items):
    '''
    Replace the content of space with items: [{'uid', 'x'?, 'y'?}, ...] (used to fill the scratch space)
    '''
    nodes, edges = {}, {}
    for entry in items:
        item = G.getuid(entry['uid'])
        if item is None:
            continue
        if 'startuid' in item:
            edges[item['uid']] = {'uid': item['uid'], 'kind': item['kind'],
                                  'startuid': item['startuid'], 'enduid': item['enduid']}
        else:
            pos = _random_pos()
            nodes[item['uid']] = {'uid': item['uid'], 'kind': item['kind'],
                                  'pos': [entry.get('x', pos[0]), entry.get('y', pos[1])]}
    space['nodes'] = nodes
    space['edges'] = edges
    space.save()

@_edits
def add_node(space, item):
    nodes = space.get('nodes', {})
    if item['uid'] not in nodes:
        nodes[item['uid']] = {'uid': item['uid'], 'kind': item['kind'], 'pos': _random_pos()}
        _save(space, 'nodes')

@_edits
def hide_items(space, uids):
    '''
    Remove items, and edges connected to them, from the space
    '''
    uids = set(uids)
    nodes = space.get('nodes', {})
    edges = space.get('edges', {})
    for uid in uids & nodes.keys():
        del nodes[uid]
    for uid, edge in list(edges.items()):
        if uid in uids or edge['startuid'] in uids or edge['enduid'] in uids:
            del edges[uid]
    _save(space, 'nodes', 'edges')

@_edits
def update_positions(space, positions, pan=None, zoom=None):
    '''
    positions: [{'uid', 'x', 'y'}] for nodes or boxes
    '''
    nodes = space.get('nodes', {})
    boxes = space.get('boxes', {})
    for p in positions:
        target = nodes.get(p['uid']) or boxes.get(p['uid'])
        if target is not None:
            target['pos'] = [p['x'], p['y']]
    if pan is not None:
        space['pan'] = pan
    if zoom is not None:
        space['zoom'] = zoom
    _save(space, 'nodes', 'boxes')

@_edits
def expand(space, node, scope):
    '''
    Add the node's neighbours to the space. scope: 'all', 'group' (In edges) or 'cite' (Cite edges).
    Return the cytoscape elements for the added edges and nodes.
    '''
    kinds = {'all': None, 'group': 'In', 'cite': 'Cite'}[scope]
    nodes = space.get('nodes', {})
    edges = space.get('edges', {})
    elements = []
    neighbours = [(e, e.start) for e in node.inE()] + [(e, e.end) for e in node.outE()]
    for edge, other in neighbours:
        if kinds is not None and edge['kind'] != kinds:
            continue
        if edge['uid'] not in edges:
            edges[edge['uid']] = {'uid': edge['uid'], 'kind': edge['kind'],
                                  'startuid': edge['startuid'], 'enduid': edge['enduid']}
        if other['uid'] not in nodes:
            nodes[other['uid']] = {'uid': other['uid'], 'kind': other['kind'], 'pos': _random_pos()}
        elements.append(_edge_element(edge))
        elements.append(_node_element(other, nodes[other['uid']], space.get('boxes', {})))
    _save(space, 'nodes', 'edges')
    return elements

#
# Boxes: labelled groupings of nodes
#
@_edits
def save_box(space, name, bgcolor=DEFAULT_BOX_COLOR, boxuid=None):
    '''
    Edit an existing box, or add a new one if boxuid is None
    '''
    boxes = space.get('boxes', {})
    if boxuid is not None:
        if boxuid not in boxes:
            raise ResourceNotFoundException("No such box")
        boxes[boxuid].update(name=name, bgcolor=bgcolor)
    else:
        boxuid = graphydb.generateUUID()
        boxes[boxuid] = {'uid': boxuid, 'name': name, 'bgcolor': bgcolor, 'pos': [0.0, 0.0]}
    _save(space, 'boxes')
    return boxuid

@_edits
def delete_box(space, boxuid):
    '''
    Delete a box, leaving its nodes in the space
    '''
    boxes = space.get('boxes', {})
    boxes.pop(boxuid, None)
    for node in space.get('nodes', {}).values():
        if node.get('box') == boxuid:
            del node['box']
    _save(space, 'boxes', 'nodes')

@_edits
def set_node_box(space, uid, boxuid=None):
    '''
    Put a node in a box, or take it out with boxuid None
    '''
    node = space.get('nodes', {}).get(uid)
    if node is None:
        raise ResourceNotFoundException("Item not in space")
    if boxuid is None:
        node.pop('box', None)
    elif boxuid in space.get('boxes', {}):
        node['box'] = boxuid
    else:
        raise ResourceNotFoundException("No such box")
    _save(space, 'nodes')

#
# Background image
#
@_edits
def set_background(space, url='', scale=1.0, opacity=1.0, image=None):
    '''
    Set the background to an uploaded image (its uid) or an image URL, or remove it
    if neither is given. A space has one or the other, never both.
    '''
    for key in ['bgurl', 'bgimage', 'bgscale', 'bgopacity']:
        if key in space:
            del space[key]
    if image or url:
        if image:
            space['bgimage'] = image
        else:
            space['bgurl'] = url
        space['bgscale'] = scale
        space['bgopacity'] = opacity
    space.save()

#
# Cytoscape elements
#
def _node_element(item, entry, boxes):
    data = {
        'id': item['uid'],
        'kind': item['kind'],
        'rat': RATING_OPACITY.get(item.get('rating', 0), 0.5),
        'label': item_label(item),
    }
    if entry.get('box') in boxes:
        data['box'] = entry['box']
        data['parent'] = f"{entry['box']}-parent"
    x, y = entry.get('pos', (0.0, 0.0))
    return {'group': 'nodes', 'data': data, 'position': {'x': x, 'y': y}}

def _edge_element(edge):
    return {'group': 'edges', 'data': {
        'id': edge['uid'],
        'kind': edge['kind'],
        'label': item_label(edge),
        'source': edge['startuid'],
        'target': edge['enduid'],
    }}

def elements(G, space):
    '''
    Cytoscape elements for everything in the space. Items no longer in the graph are dropped from the space.
    '''
    nodes = space.get('nodes', {})
    edges = space.get('edges', {})
    boxes = space.get('boxes', {})
    out = []
    # uids of items no longer in the graph (and edges left dangling), to drop from the space
    gone = {'nodes': set(), 'edges': set()}

    for uid, entry in list(nodes.items()):
        item = G.getuid(uid)
        if item is None:
            del nodes[uid]
            gone['nodes'].add(uid)
        else:
            out.append(_node_element(item, entry, boxes))

    for uid, entry in list(edges.items()):
        item = G.getuid(uid)
        if item is None or entry['startuid'] not in nodes or entry['enduid'] not in nodes:
            del edges[uid]
            gone['edges'].add(uid)
        else:
            out.append(_edge_element(item))

    used_boxes = {entry['box'] for entry in nodes.values() if entry.get('box') in boxes}
    for uid, box in boxes.items():
        data = {'id': uid, 'kind': 'box', 'label': box['name'], 'bgcolor': box.get('bgcolor', DEFAULT_BOX_COLOR)}
        if uid in used_boxes:
            # compound parent holding the box label and its nodes
            data['parent'] = f"{uid}-parent"
            out.append({'group': 'nodes', 'selectable': False, 'data': {
                'id': data['parent'], 'box': uid, 'kind': 'boxparent', 'label': '', 'bgcolor': data['bgcolor']}})
        x, y = box.get('pos', (0.0, 0.0))
        out.append({'group': 'nodes', 'selectable': False, 'data': data, 'position': {'x': x, 'y': y}})

    if gone['nodes'] or gone['edges']:
        with _editing(space):
            # space was re-read: drop only what was found missing, keeping any concurrent additions
            for key, uids in gone.items():
                for uid in uids:
                    space.get(key, {}).pop(uid, None)
            _save(space, 'nodes', 'edges')
    return out

def item_label(n):
    '''
    Label for a node or edge in the space graph
    '''
    kind = n['kind']
    if kind == 'Document':
        rating = "★"*n.get('rating', 0)
        return f"{rating + chr(10) if rating else ''}{n.get('citekey','???')}\n{_clean(n.get('title','???'))}"
    elif kind == 'Person':
        return _clean(n.get('family', '???'))
    elif kind in ('Source', 'Group'):
        return n.get('name', '???')
    elif kind == 'File':
        return n.get('mime_type', '???')
    elif kind == 'Missing':
        return n.get('citekey', '???')
    elif kind in ('Author', 'Editor', 'Attached'):
        return f"{kind} {n.get('order','?')}"
    return kind

def _clean(text):
    '''
    Strip characters like newlines that are problematic in labels
    '''
    return ''.join(c for c in text if c.isprintable())
