from math import ceil
import tornado.ioloop
import tornado.web

from collections import Counter
from . import search, util

def getYearCounts(n, kind):
    papers = n.inN('e.data.kind==:k',k=kind)
    #counts = Counter([y[0] for y in papers.get('date') if isinstance(y, list) and isinstance(y[0], int)])
    years = []
    for p in papers:
        if 'date' in p:
            years.append(p['date'][0])
    counts = Counter(years)
    return counts





def moreInfoGroup(n, page=1):
    counts = getYearCounts(n, "In")
    years = list(range(min(counts), max(counts)+1))
    n['_papers_years'] = years
    n['var_papers_counts'] = [counts[y] for y in years]

    PAGE_SIZE = search.PAGE_SIZE

    # Collect documents by group
    docs = n.inN('e.kind = "In"')
    # sort docs
    docs.sort(key=lambda x: x.get('date',[0])[0])

    n['_documents'] = pagefull(docs, page, PAGE_SIZE)

    for doc in n['_documents']:
        search.collectDocumentInfo(doc)

    pages = ceil(len(docs)/PAGE_SIZE)
    n['_pages'] = pages


    return n

def moreInfoPerson(n, page=1):
    counts = getYearCounts(n, "Author")
    years = list(range(min(counts), max(counts)+1))
    n['_papers_years'] = years
    n['var_papers_counts'] = [counts[y] for y in years]

    PAGE_SIZE = search.PAGE_SIZE

    # Collect documents by person
    docs = n.inN('e.kind = "Author"')
    # sort docs
    docs.sort(key=lambda x: x.get('date',[0])[0])

    n['_documents'] = pagefull(docs, page, PAGE_SIZE)

    for doc in n['_documents']:
        search.collectDocumentInfo(doc)

    pages = ceil(len(docs)/PAGE_SIZE)
    n['_pages'] = pages

    return n

def pagefull(items, page, pagesize):

    N = len(items)
    first = (page-1)*pagesize
    last = min((page)*pagesize, N)

    return items[first:last]




class Handler(tornado.web.RequestHandler):
    def get(self, uid):

        g=self.settings['g']
        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        # Dispatch to specialised handlers
        if item['kind']=='Document':
            self.renderDocument(item)
        elif item['kind']=='Person':
            self.renderPerson(item)
        elif item['kind']=='Group':
            self.renderGroup(item)
        elif item['kind']=='Source':
            self.renderSource(item)
        else:
            self.renderNode(item)


    def renderPerson(self, node):
        page = int(self.get_argument('page', default='1'))

        search.collectPersonInfo(node)
        moreInfoPerson(node, page)
        url = "/view/{}?tmp=1".format(node['uid'])
        self.render("view_person.html", title=util.defaultLabel(node),
                    node=node, url=url, page=page)

    def renderDocument(self, node):
        page = int(self.get_argument('page', default='1'))

        g=node.graph
        groupcmds = self.get_arguments('group')

        groups = node.outN('e.kind == "In"')
        for cmdgrp in groupcmds:
            # Apply the commands in order
            cmd = cmdgrp[0]
            name = cmdgrp[1:]
            if cmd == '+':
                pass
            elif cmd == '-':
                pass
            elif cmd == '#':
                pass
            else:
                # just ignore invalid commands
                pass

        possiblegroupcmds = None
        search.collectDocumentInfo(node)

        groups = g.fetch('(n:Group)')
        groups.sort(key=lambda x:x['name'])
        currentgroups = [l['name'] for l in node['var_groups']]
        possiblegroupcmds = []
        for group in groups:
            if group['name'] in currentgroups:
                possiblegroupcmds.append("-"+group['name'])
            else:
                possiblegroupcmds.append("+"+group['name'])

        url=''
        self.render("view_document.html", title=util.defaultLabel(node),
                    node=node, url=url, page=page, possiblegroupcmds=possiblegroupcmds)

    def renderGroup(self, node):
        page = int(self.get_argument('page', default='1'))
        search.collectGroupInfo(node)
        moreInfoGroup(node, page)
        url = "/view/{}?tmp=1".format(node['uid'])
        self.render("view_group.html", title=util.defaultLabel(node),
                    node=node, url=url, page=page)

    def renderSource(self, node):
        page = int(self.get_argument('page', default='1'))

        search.collectSourceInfo(node)

        url=''
        self.render("view_source.html", title=util.defaultLabel(node),
                    node=node, url=url, page=page)

       
    def renderNode(self, node):
        '''
        Generic view of a node in the graph
        '''

        self.render("view_node.html", node=node, title="Node View")

    def renderEdge(self, edge):
        '''
        Generic view of an edge in the graph
        '''
        pass
