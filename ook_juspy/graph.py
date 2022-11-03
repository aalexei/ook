import justpy as jp
import json
from . import base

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


async def page_ready(self, msg):
    wp = msg.page
    await wp.run_javascript("""
    cyto = cytoscape({
        container: document.getElementById('cy'), // container to render in
        elements: %s,
        style: %s,
        layout: {name: 'cose', animate: false},
    });

        cyto.cxtmenu({
    selector: 'node, edge',
    commands: [
        { content: '<i class="eye icon"></i>View Page',
        select: function(ele){
            window.open("/view/"+ele.id());
        }},

        { content: '<i class="eye icon"></i>Nearest Neighbours',
        select: function(ele){
            window.open('/graph/nn/'+ele.id());
        }},

        { content: '<i class="edit icon"></i>Edit',
        select: function(ele){
            window.open("/edit/"+ele.id());
        }},

        { content: '<i class="circle icon"></i>Select',
        select: function(ele){
            ele.select();
        }},
]});

cyto.cxtmenu({
    selector: 'core',

    commands: [
        { content: '<i class="expand arrows alternate icon"></i>Fit',
        select: function(){
            cy.fit();
        }},

        { content: 'bg2',
        select: function(){
            console.log( 'bg2' );
        }}
]});

cyto.compoundDragAndDrop({

});

    """%(json.dumps(wp.graph_elements), json.dumps(graph_stylesheet)))




@jp.SetRoute('/graph')
async def graph(request):
    if not base.loggedin(request):
        return jp.redirect('/login')

    wp = base.OokPage(title="Ook graph", session_id=request.session_id)

    wp.on('page_ready', page_ready)

    wp.head_html ="""
    <style>
    #cy {
        width: 100%;
        height: 100vh;
        position: absolute;
        left: 0;
        top: 0;
        float: left;
        /* display: block; */
        border: 1px solid #cccccc;
    }
    </style>
    <script src="/static/js/cytoscape.min.js"></script>
    <script src="/static/js/cytoscape-cxtmenu.js"></script>
    <script src="/static/js/cytoscape-compound-drag-and-drop.js"></script>
    """

    cydiv = jp.Div(a=wp.content,id="cy")

    wp.graph_elements = {'nodes':[], 'edges':[]}

    G = jp.app.state.G

    nodes = G.fetch('(n:Document)')
    for n in nodes[:30]:
        node = {'data':{'id':n['uid'], 'label':n.get('title','???'), 'kind':n['kind']}}
        wp.graph_elements['nodes'].append(node)

    return wp


# old functions to canibalise:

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

# class NnHandler(util.BaseHandler):
#     '''
#     Generate a starting graph from nearest neighbours of given node/edge
#     '''

#     def get(self, uid):
#         g=self.settings['g']
#         item = g.getuid(uid)
#         if item is None:
#             raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

#         if isinstance(item, Node):
#             nodes = NSet([item])
#             edges = ESet()
#         else:
#             nodes = NSet()
#             edges = ESet([item])


#         elements = neighbouthooddata(nodes, edges)
#         elements = json.dumps(elements)

#         self.render("graph.html", title="graph",
#                     elements = elements, graph_stylesheet=util.graph_stylesheet,
#                     )
