from math import ceil
import tornado.ioloop
import tornado.web
import json

from collections import Counter
from . import search, util
from ook_core.graphydb import NSet, ESet, Node, Edge

# def getYearCounts(n, kind):
#     papers = n.inN('e.data.kind==:k',k=kind)
#     #counts = Counter([y[0] for y in papers.get('date') if isinstance(y, list) and isinstance(y[0], int)])
#     years = []
#     for p in papers:
#         if 'date' in p:
#             years.append(p['date'][0])
#     counts = Counter(years)
#     return counts


# def pagefull(items, page, pagesize):

#     N = len(items)
#     first = (page-1)*pagesize
#     last = min((page)*pagesize, N)

#     return items[first:last]

def neighbouthooddata(basenodes, baseedges):
    '''
    Collect data on graph neighbourhood for cytoscape
    basenodes is an NSet, edgenodes is an ESet
    '''

    # grab all the edges
    edges = basenodes.bothE() | baseedges

    # union of edge nodes and original set
    nodes = basenodes | edges.start | edges.end

    # add annotated files
    for node in nodes:
        if node['kind']=="File":
            e = node.outE('e.kind = "Annotated"')
            edges |= e
            nodes |= e.start | e.end

    # collect data for graph
    nodedata = []
    edgedata = []

    for n in nodes:
        ndata = {"id":n['uid'], 'kind':n['kind']}
        ndata['label'] = util.defaultNodeLabel(n)
        nodedata.append({'data':ndata})

    for e in edges:
        edata = {'id':e['uid'], 'kind':e['kind'], 'source':e['startuid'], 'target':e['enduid']}
        edata['label'] = util.defaultEdgeLabel(e)
        edgedata.append({'data':edata})


    elements = {"nodes":nodedata, "edges":edgedata}

    return elements

class NnHandler(util.BaseHandler):
    '''
    Generate a starting graph from nearest neighbours of given node/edge
    '''

    def get(self, uid):
        g=self.settings['g']
        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        if isinstance(item, Node):
            nodes = NSet([item])
            edges = ESet()
        else:
            nodes = NSet()
            edges = ESet([item])

        
        elements = neighbouthooddata(nodes, edges)
        elements = json.dumps(elements)

        self.render("graph.html", title="graph",
                    elements = elements, graph_stylesheet=util.graph_stylesheet,
                    )

       
class Handler(util.BaseHandler):

    def get(self):
        self.post()

    def post(self):
        datastr = self.get_argument('data', '')
        # body = self.request.body.decode('utf-8')
        # print(body)
        data = json.loads(datastr)

        g=self.settings['g']
        nodes = NSet()
        for uid in data['nodes']:
            nodes.add(g.getuid(uid))

        elements = neighbouthooddata(nodes)
        neighbourhood = json.dumps(elements)

        self.render("graph.html", title="graph",
                    neighbourhood=neighbourhood, graph_stylesheet=util.graph_stylesheet,
                    )

