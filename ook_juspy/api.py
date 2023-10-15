import justpy as jp
import json
from . import base
from ook_core import ook
import starlette
import logging
import ariadne

# TODO should lock down API!

@jp.SetRoute('/citekey///{citekey}') # for logseq which forces // on urls
@jp.SetRoute('/citekey/{citekey}')
def citekey(request):
    '''
    Find reference by citekey
    - redirect to proper view if found
    - Display list of possible matches when duplicates
    - Display error if nothing matches
    '''

    G = jp.app.state.G
    citekey = request.path_params.get('citekey', '')
    wp = base.OokPage(title="Ook API", session_id=request.session_id)
    row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")

    dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)
    if len(dnodes) == 1:
        dnode = dnodes.one
        wp.redirect = '/view/%s'%dnode['uid']

    elif len(dnodes) > 1:
        jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"Multiple '{citekey}' matches", dense=True)
        wp.page_title.text=f"Multiple '{citekey}' matches"
        wp.title=f"{citekey} matches"

        row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
        nl = base.NodeList(a=row, nodes=dnodes, kind="Document")

    else:
        # TODO search for Missing with citekey
        mnode = G.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey',citekey=citekey).one
        if mnode is not None:
            wp.redirect = '/view/%s'%mnode['uid']
        else:
            jp.Div(a=row, classes="text-h4 q-pa-sm", text=f'Citekey "{citekey}" not found.', dense=True)

    return wp

#@jp.SetRoute('/api')
def detail(request):
    '''
    Implement an API

    cmd=view & citekey=xxx
    cmd=details & citekey=xxx or uid=xxx
    '''

    #base.setSessionId(request)

    G = jp.app.state.G

    citekey = request.path_params.get('citekey', None)
    print(citekey)
    dnode = getDocumentFromCitekey(citekey)

    if dnode is None:
        # try to get it from uid
        dnode = getDocumentFromFileUID(citekey)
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

jp.app.routes.insert(0, starlette.routing.Route('/detail/{citekey}', endpoint=detail))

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

#---------------------------------------------------------------------
#  GraphQL`
#---------------------------------------------------------------------

#
# Schema
#
type_defs = ariadne.gql("""
type Query {
    "Fetch all nodes or specific kind"
    nodes(kind:Kinds, limit:Int, offset:Int): [Node]!

    "Get a specific node"
    node(uid:String!): Node

    "Get Document based on citekey"
    citekey(citekey:String!): Node
}

enum Kinds {
    Document
    Person
    Group
    Missing
    File
    Source
}

type Affiliation {
    name: String
    location: String
}

type Name {
    given: [String]
    family: String
    prefix: String
    Suffix: String
    orcid: String
    affiliation: Affiliation
}

type Source {
    type: String
    name: String
    location: String
}

type Url {
    name: String
    url: String
}

type Published {
    reference: String
    doi: String
    url: String
}

type Node {
    uid: String!
    kind: String!
    ctime: Float!
    mtime: Float!

    type: String
    title: String
    author: [Name]
    source: Source
    date: [Int]
    citekey: String
    rating: Int
    annotate: String
    citations: String
    comment: String

    doi: String
    issn: String
    volume: String
    issue: String
    urls: [Url]
    url: String
    notes: String
    startpage: String
    endpage: String
    articleid: String
    abstract: String
    number: String
    references: [String]

    publisher: String
    editor: [Name]
    location: String
    edition: String
    isbn: [String]

    booktitle: String

    preprintid: String
    preprintclass: String
    preprintversion: Int
    published: Published

    degree: String

    given: [String]
    family: String
    orcid: String
    affiliation: Affiliation

    abbreviation: String
    summary: String
    name: String

    description: String

    size: Float
    mime_type: String
    pages: Int
    ext: String
    role: String
    preprintsource: String

    reference: String

}
""")

#query = ariadne.QueryType()
query = ariadne.ObjectType("Query")

#
# Resolvers
#
@query.field("nodes")
def nodes(*_, kind=None, limit=None, offset=None):
    G = jp.app.state.G
    if kind is None:
        if limit is None:
            all_nodes = G.fetch('(n)', LIMIT=limit, OFFSET=offset)
    else:
        all_nodes = G.fetch('(n:%s)'%kind, LIMIT=limit, OFFSET=offset)
    nodes = []
    for n in all_nodes:
        nodes.append(n.data.copy())
        #ook.copyExistingKeys()

    return nodes

@query.field("node")
def node(*_, uid):
    G = jp.app.state.G
    item = G.getuid(uid)
    if item is None:
        data = None
    else:
        data = item.data.copy()

    return data

@query.field("citekey")
def getcitekey(*_, citekey):
    G = jp.app.state.G
    item = getDocumentFromCitekey(citekey)
    if item is None:
        data = None
    else:
        data = item.data.copy()

    return data

schema = ariadne.make_executable_schema(type_defs, query)

#
# GraphQL Routes
#
def graphqlPlayground(request):

    return starlette.responses.HTMLResponse(ariadne.constants.PLAYGROUND_HTML)
jp.app.routes.insert(0,starlette.routing.Route('/graphql', endpoint=graphqlPlayground,  methods=["GET"]))


async def graphql(request):
    data = await request.json()

    token = request.headers.get('Authorization')
    apitoken = jp.config('API_TOKEN')
    status_code = 400
    if token == apitoken:
        success, result = ariadne.graphql_sync(
            schema,
            data,
            context_value=request,
            #debug=app.debug
        )
        status_code = 200 if success else 400
    else:
        # TODO should there be a nicer result?
        result={}
    return starlette.responses.JSONResponse(result, status_code=status_code)

jp.app.routes.insert(0,starlette.routing.Route('/graphql', endpoint=graphql,  methods=["POST"]))
