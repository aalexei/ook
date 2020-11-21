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

class NnHandler(tornado.web.RequestHandler):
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

       
class Handler(tornado.web.RequestHandler):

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

    # def get(self, uid):

    #     g=self.settings['g']
    #     item = g.getuid(uid)
    #     if item is None:
    #         raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

    #     # Dispatch to specialised handlers
    #     if item['kind']=='Document':
    #         self.renderDocument(item)
    #     elif item['kind']=='Person':
    #         self.renderPerson(item)
    #     elif item['kind']=='Group':
    #         self.renderGroup(item)
    #     elif item['kind']=='Source':
    #         self.renderSource(item)
    #     else:
    #         self.renderNode(item)


    # def renderPerson(self, node):
    #     page = int(self.get_argument('page', default='1'))

    #     search.collectPersonInfo(node)
    #     counts = getYearCounts(node, "Author")
    #     if len(counts)>0:
    #         years = list(range(min(counts), max(counts)+1))
    #     else:
    #         years = []
    #     node['_papers_years'] = years
    #     node['var_papers_counts'] = [counts[y] for y in years]

    #     PAGE_SIZE = search.PAGE_SIZE

    #     # Collect documents by person
    #     docs = node.inN('e.kind = "Author"')
    #     # sort docs
    #     docs.sort(key=lambda x: x.get('date',[0])[0])

    #     node['_documents'] = pagefull(docs, page, PAGE_SIZE)

    #     for doc in node['_documents']:
    #         search.collectDocumentInfo(doc)

    #     neighbourhood = json.dumps(util.neighbouthooddata(NSet([node])))
    #     pages = ceil(len(docs)/PAGE_SIZE)
    #     node['_pages'] = pages
    #     url = "/view/{}?tmp=1".format(node['uid'])
    #     self.render("view_person.html", title=util.defaultLabel(node),
    #                 node=node, url=url, page=page,
    #                 neighbourhood=neighbourhood, graph_stylesheet=util.graph_stylesheet,
    #                 )

    # def renderDocument(self, node):
    #     page = int(self.get_argument('page', default='1'))

    #     # Check to see if there are any modification to the groups
    #     groupcmds = self.get_arguments('group')

    #     currentgroups = node.outN('e.kind == "In"')
    #     for cmdgrp in groupcmds:
    #         # Apply the commands in order
    #         cmd = cmdgrp[0]
    #         name = cmdgrp[1:]
    #         if cmd == '+':
    #             if name not in currentgroups.get('name'):
    #                 # Does the group exist?
    #                 grp = node.graph.fetch('(n:Group)',WHERE='n.data.name = :name',name=name).one
    #                 if grp is None:
    #                     grp = node.graph.Node('Group', name=name).save()
    #                 node.graph.Edge(node, 'In', grp).save()
    #                 currentgroups.append(grp)

    #         elif cmd == '-':
    #             if name in currentgroups.get('name'):
    #                 grp = currentgroups.filter_fnmatch(name=name).one
    #                 if grp is not None:
    #                     for e in node.graph.fetch('(n1) -[e:In]> (n2)', WHERE=['n1.uid == :n1','n2.uid == :n2'], n1=node['uid'], n2=grp['uid']):
    #                         e.delete()

    #         else:
    #             # just ignore invalid commands
    #             pass

    #     possiblegroupcmds = None
    #     search.collectDocumentInfo(node)

    #     g=node.graph
    #     groups = g.fetch('(n:Group)')
    #     groups.sort(key=lambda x:x['name'])
    #     currentgroups = [l['name'] for l in node['var_groups']]
    #     possiblegroupcmds = []
    #     for group in groups:
    #         if group['name'] in currentgroups:
    #             possiblegroupcmds.append("-"+group['name'])
    #         else:
    #             possiblegroupcmds.append("+"+group['name'])


    #     neighbourhood = json.dumps(util.neighbouthooddata(NSet([node])))

    #     url=''
    #     self.render("view_document.html", title=util.defaultLabel(node),
    #                 node=node, url=url, page=page, possiblegroupcmds=possiblegroupcmds,
    #                 neighbourhood=neighbourhood, graph_stylesheet=util.graph_stylesheet)

    # def renderGroup(self, node):
    #     page = int(self.get_argument('page', default='1'))
    #     search.collectGroupInfo(node)


    #     counts = getYearCounts(node, "In")
    #     if len(counts)>0:
    #         years = list(range(min(counts), max(counts)+1))
    #     else:
    #         years = []
    #     node['_papers_years'] = years
    #     node['var_papers_counts'] = [counts[y] for y in years]

    #     PAGE_SIZE = search.PAGE_SIZE

    #     # Collect documents by group
    #     docs = node.inN('e.kind = "In"')
    #     # sort docs
    #     docs.sort(key=lambda x: x.get('date',[0])[0])

    #     node['_documents'] = pagefull(docs, page, PAGE_SIZE)

    #     for doc in node['_documents']:
    #         search.collectDocumentInfo(doc)

    #     pages = ceil(len(docs)/PAGE_SIZE)
    #     node['_pages'] = pages


    #     # moreInfoGroup(node, page)
    #     url = "/view/{}?tmp=1".format(node['uid'])
    #     self.render("view_group.html", title=util.defaultLabel(node),
    #                 node=node, url=url, page=page)

    # def renderSource(self, node):
    #     page = int(self.get_argument('page', default='1'))

    #     search.collectSourceInfo(node)

    #     url=''
    #     self.render("view_source.html", title=util.defaultLabel(node),
    #                 node=node, url=url, page=page)


    # def renderNode(self, node):
    #     '''
    #     Generic view of a node in the graph
    #     '''

    #     self.render("view_node.html", node=node, title="Node View")

    # def renderEdge(self, edge):
    #     '''
    #     Generic view of an edge in the graph
    #     '''
    #     pass
