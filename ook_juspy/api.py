import justpy as jp
import json
from . import base
from ook_core import ook
import starlette
import logging

# TODO cannot handle mixed return types
# TODO should lock down API
# TODO have consisten return type in API (not web/ JSON / redirect etc) - split these into two points

#@jp.SetRoute('/api')
def api(request):
    '''
    Implement an API

    cmd=view & citekey=xxx
    cmd=details & citekey=xxx or uid=xxx
    '''

    base.setSessionId(request)

    cmd = request.query_params.get('cmd','none')
    G = jp.app.state.G

    #
    # View
    #
    if cmd=='view':
        citekey = request.query_params.get('citekey','')
        dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)
        if len(dnodes) == 1:
            dnode = dnodes.one
            wp = base.OokPage(session_id=request.session_id)
            wp.redirect = '/view/%s'%dnode['uid']
            return wp

        elif len(dnodes) > 1:
            wp = base.OokPage(title="Ook API", session_id=request.session_id)
            row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")

            jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"Multiple '{citekey}' matches", dense=True)
            wp.page_title.text=f"Multiple '{citekey}' matches"
            wp.title=f"{citekey} matches"

            row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
            nl = base.NodeList(a=row, nodes=dnodes)

            return wp

        else:
            # TODO search for Missing with citekey
            mnode = G.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey',citekey=citekey).one
            print(mnode)
            if mnode is not None:
                wp = base.OokPage(session_id=request.session_id)
                wp.redirect = '/view/%s'%mnode['uid']
                return wp
            else:
                raise Exception('citekey %s not found'%citekey)

    #
    # Details
    #
    elif cmd=='details':
        citekey = request.query_params.get('citekey',None)
        uid = request.query_params.get('uid',None)
        dnode = getDocumentFromCitekey(citekey)
        if dnode is None:
            # try to get it from uid
            dnode = getDocumentFromFileUID(uid)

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

        return starlette.responses.JSONResponse(data)

    data = {'cmd':cmd, 'error':'Unknown command'}

    wp = base.OokPage(title="Ook API", session_id=request.session_id)
    wp.html = json.dumps(data)
    return wp

jp.app.routes.insert(0, starlette.routing.Route('/api', endpoint=api))

def getDocumentFromCitekey(citekey):
    '''
    Return document node from a citekey or None
    '''
    G = jp.app.state.G
    if citekey is None:
        return None

    dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)
    if len(dnodes)==0:
        logging.error(f'Citekey "{citekey}" failed to match any documents.')
        return None
    elif len(dnodes)>1:
        logging.error(f'Multiple documents matched citekey "{citekey}". Returning details for first match.')
        return dnodes.one
    else:
        return dnodes.one


def getDocumentFromFileUID(uid):
    '''
    Return Document node from Document/File/Annotated File uid or None
    '''

    G = jp.app.state.G
    node = G.getuid(uid)

    if node is None:
        return None

    if node['kind']=='Document':
        # already a Document, just return it
        return node

    if node['kind']!='File':
        return None

    # first check to see if it's an annotated file
    parent=node.inN('e.kind="Annotated"').one
    if parent is not None and parent['kind']=='File':
        # step up one link in the chain
        node=parent

    parent=node.inN('e.kind="Attached"').one
    if parent is not None and parent['kind']=='Document':
        return parent

    return None
