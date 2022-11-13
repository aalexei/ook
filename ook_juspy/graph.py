import justpy as jp
import json
from . import base
from .cytoscape import Cytoscape
from ook_core import ook, graphydb

graph_stylesheet=[
    {'selector': 'edge',
        'style': {'target-arrow-shape': 'triangle',
                'curve-style': 'bezier',
                'text-rotation':'autorotate',
                'label':'data(label)',
                'text-wrap':'wrap',
                'color':'white',
                'width':5,
                'font-size':4}},

    {'selector': 'node',
        'style': {'content': 'data(label)', 'font-size':5,
                'width':'60px',
                'text-wrap':'wrap',
                'text-max-width':'50px',
                'text-outline-width': 1,
                'text-halign':'center',
                'text-valign':'center'}},

    {'selector': 'node:parent',
        'style': {'background-color':'#FF0000',
                  'background-opacity':0.3,}},

    {'selector': 'node[kind="Document"]',
        'style': {'shape': 'rectangle',
                  'background-color':'#D6EED6',
                  'text-outline-color':'#D6EED6',
                  }},

    {'selector': 'node[kind="Group"]',
        'style': {'shape': 'hexagon',
                  'background-color':'#92B3A6',
                  'text-outline-color':'#92B3A6',
                  }},

    {'selector': 'node[kind="Person"]',
        'style': {'shape': 'ellipse',
                  'background-color':'#90ABC3',
                  'text-outline-color':'#90ABC3',
                  }},

    {'selector': 'node[kind="Source"]',
        'style': {'shape': 'octagon',
                  'background-color':'#A3A4C2',
                  'text-outline-color':'#A3A4C2',
                  }},

    {'selector': 'node[kind="File"]',
        'style': {'background-color': '#eee',
                  'shape': 'diamond',
                  'text-outline-color':'#eee',
                  }},

    {'selector': 'node[kind="Missing"]',
        'style': {'background-color': '#ffcc99',
                  'shape': 'round-triangle',
                  'text-outline-color':'#ffcc99',
                  }},

    {'selector': 'node:selected',
        'style': {'background-color':'#f0eaaf',
                  'text-outline-color':'#f0eaaf',
                  }},

    {'selector': 'edge:selected',
        'style': {'line-color':'#f0eaaf',
                  'target-arrow-color': '#f0eaaf',
                  }},
]


ctxmenuconfig = """
cyto.cxtmenu({
    selector: 'core',

    commands: [
        { content: 'Fit',
        select: function(){
            cyto.fit();
        }},

        { content: 'bg',
        select: function(){
            console.log( 'bg' );
            const edata = {
                'event_type': 'ctxmenu',
                'data': 'bg',
                'id': props.jp_props.id,
                'page_id': page_id,
                'websocket_id': websocket_id
            };
            send_to_server(edata, 'event');
        }}
]});
cyto.cxtmenu({
    selector: 'node, edge',
    commands: [
        { content: 'View Page',
        select: function(ele){
            window.open("/view/"+ele.id());
        }},
        { content: 'Nearest Neighbours',
        select: function(ele){
            window.open('/graph/nn/'+ele.id());
        }},
        { content: 'Select',
        select: function(ele){
            ele.select();
        }},
]});
"""

def defaultNodeLabel(n):
    if n['kind']=='Document':
        label = n.get('title','???')
    elif n['kind']=='Person':
        label = n.get('family', '???')
    elif n['kind']=='Source':
        label = n.get('name', '???')
    elif n['kind']=='Group':
        label = n.get('name', '???')
    elif n['kind']=='File':
        label = n.get('mime_type', '???')
    else:
        label = '???'
    return label

def defaultEdgeLabel(e):

    if e['kind'] == "Author" and 'order' in e:
        label = "{kind} {order}".format(**e)
    else:
        label = e['kind']

    return label


@jp.SetRoute('/graph/nn/{uid}')
async def graph(request):
    if not base.loggedin(request):
        return jp.redirect('/login')


    G = jp.app.state.G
    uid = request.path_params.get('uid')

    items = graphydb.NSet()
    item=G.getuid(uid.strip())
    if item is not None:
        items.add(item)

    wp = base.OokPage(title="Ook graph", session_id=request.session_id)

    wp.head_html = '''
    <script src="https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.21.1/cytoscape.min.js"></script>
    <script src="/static/js/cytoscape-cxtmenu.js"></script>
    <script src="/static/js/cytoscape-compound-drag-and-drop.js"></script>
    '''

    elements = neighbouthooddata(items)

    layout = {'name': 'cose', 'animate': False}

    cyto = Cytoscape(a=wp.content,
                     style = 'float:left; left:0; top:0; width: 100%; height: 95vh;',
                     classes='bg-primary',
                     elements = elements,
                     graphstyle = graph_stylesheet,
                     minZoom = 0.01,
                     maxZoom = 200,
                     layout = layout,
                     allowed_events = ['ctxmenu','free','tap'],
                     plugins = [ctxmenuconfig],
                     )

    return wp


def neighbouthooddata(basenodes):
    '''
    Collect data on graph neighbourhood for cytoscape
    '''

    # grab all the edges
    edges = basenodes.bothE()

    # union of edge nodes and original set
    nodes = basenodes | edges.start | edges.end

    # add annotated files
    for node in nodes:
        if node['kind']=="File":
            e = node.outE('e.kind = "Annotated"')
            edges |= e
            nodes |= e.start | e.end

    nodedata = []
    edgedata = []

    for n in nodes:
        ndata = {"id":n['uid'], 'kind':n['kind']}
        ndata['label'] = defaultNodeLabel(n)
        nodedata.append({'data':ndata})

    for e in edges:
        edata = {'id':e['uid'], 'kind':e['kind'], 'source':e['startuid'], 'target':e['enduid']}
        edata['label'] = defaultEdgeLabel(e)
        edgedata.append({'data':edata})


    elements = {"nodes":nodedata, "edges":edgedata}

    return elements
