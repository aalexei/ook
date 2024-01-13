#!/usr/bin/env python3
from ook_core import ook
import string

def defaultItemLabel(n):
    '''
    Set the node labels
    '''
    if n['kind']=='Document':
        year = n.get('date',[0])[0]
        citekey = n.get('citekey','???')
        rating = "★"*n.get('rating',0)
        if len(rating)>0:
            rating+="\n"
        label = f"{rating}{citekey}\n{cleanTitle(n.get('title','???'))}"
    elif n['kind']=='Person':
        label = cleanTitle(n.get('family', '???'))
    elif n['kind']=='Source':
        label = n.get('name', '???')
    elif n['kind']=='Group':
        label = n.get('name', '???')
    elif n['kind']=='File':
        label = n.get('mime_type', '???')
    elif n['kind']=='Missing':
        label = n.get('citekey', '???')
    elif n['kind']=='Author':
        label = f"Author {n.get('order','?')}"
    elif n['kind']=='Editor':
        label = f"Editor {n.get('order','?')}"
    elif n['kind']=='Attached':
        label = f"Attached {n.get('order','?')}"
    else:
        label = n['kind']

    return label

def cleanTitle(text):
    '''
    strip out characters like "\n"
    '''
    # the ' character causes problems in title for some reason
    # TODO maybe escape rather than filter? N.B html.escape removes spaces
    punc = """ !"#$%&()*+,-./:;<=>?@[\]^_`{|}~."""
    allowed = string.ascii_letters+string.digits+punc
    return ''.join(x for x in text if x in allowed)

class Link:

    def __init__(self, edge=None, node=None, direction=0, present=False):
        self.node = node
        self.edge = edge
        self.direction = direction
        self.present = False

def enhanceItem(item):
    '''
    Add extra info to node or edge
    '''
    G = item.graph
    kind = item['kind']

    # neighbourhood
    neighbourhood = []
    if 'startuid' not in item:
        for e in item.inE():
            neighbourhood.append(Link(e, e.start, -1))
        for e in item.outE():
            neighbourhood.append(Link(e, e.end, 1))
    item['_neighbourhood'] = neighbourhood

    # spcialised info
    if kind == 'Document':
        item['_authors'] = ook.getAuthorList(item)
        item['_ref'] = ook.formatReference(item)

    elif kind == 'Missing':
        context = []
        for e in item.inE():
            context.extend(e.get('context',[]))
        item['_context'] = context

def inclusionFilter(filter_string, item_list, exclude_list=[]):
    '''
    Search for matching items: filered items includes all substrings
    '''
    out = []
    filter_pieces = filter_string.split()
    for item in item_list:
        if item in exclude_list:
            break
        for f in filter_pieces:
            if f.lower() not in item.lower():
                break
        else:
            out.append(item)

    return out
