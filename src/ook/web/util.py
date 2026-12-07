#!/usr/bin/env python3
from ..core import ook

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

    # specialised info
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
            continue
        for f in filter_pieces:
            if f.lower() not in item.lower():
                break
        else:
            out.append(item)

    return out
