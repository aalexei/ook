from math import ceil
import tornado.ioloop
import tornado.web
import json, re

from collections import Counter
from . import search, util
from ook_core.graphydb import NSet
from ook_core.bibtex import toBibEntry
from ook_core.ook import copyExistingKeys, formatReference

def getYearCounts(n, kind):
    papers = n.inN('e.data.kind==:k',k=kind)
    #counts = Counter([y[0] for y in papers.get('date') if isinstance(y, list) and isinstance(y[0], int)])
    years = []
    for p in papers:
        if 'date' in p:
            years.append(p['date'][0])
    counts = Counter(years)
    return counts


def pagefull(items, page, pagesize):

    N = len(items)
    first = (page-1)*pagesize
    last = min((page)*pagesize, N)

    return items[first:last]


def augmentcontext(contexts, currentkey, g):
    htmlcontexts = []
    for text in contexts:
        text = re.sub('=='+currentkey, '<span class="ui black circular label empty"></span>', text)
        for i,ref in enumerate(re.findall('==\w+', text)):
            node = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=ref[2:]).one
            if node is not None:
                text = re.sub(ref, '<a class="ui olive circular label mini citation" data-title="{}" data-content="{}" href="/view/{}">{}</a>'.format(ref[2:], node.get('title','no-title'), node['uid'], node.get("citekey","")), text)
            else:
                text = re.sub(ref, '<a class="ui orange circular label mini citation" data-title="{}" href="/citekey/{}">{}</a>'.format(ref[2:], ref[2:], ref[2:]), text)


        htmlcontexts.append(text)

    return htmlcontexts

class CiteToJSONHandler(util.BaseHandler):
    def set_default_headers(self):
        self.set_header("Content-Type", 'application/json')

    def get(self, citekey):

        g=self.settings['g']
        dnodes = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)

        data = {'citekey':citekey, 'title':'Unknown', 'names':'', 'ref':'', 'year':0}
        if len(dnodes) == 1:
            dnode = dnodes.one
            data['title'] = dnode.get('title','')
            ref = formatReference(dnode)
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

            if 'date' in dnode:
                data['year'] = dnode['date'][0]

        self.write(json.dumps(data))

class CiteHandler(util.BaseHandler):
    def get(self, citekey):

        g=self.settings['g']
        dnodes = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)

        if len(dnodes) == 1:
            dnode = dnodes.one
            self.redirect('/view/%s'%dnode['uid'])
        elif len(dnodes) > 1:
            self.render("view_citekeys.html", citekey=citekey, nodes=dnodes)

        else:
            # TODO search for Missing with citekey
            mnode = g.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey',citekey=citekey).one
            if mnode is not None:
                self.redirect('/view/%s'%mnode['uid'])
            else:
                raise tornado.web.HTTPError(status_code=404, log_message="citekey %s not found"%citekey)

class Handler(util.BaseHandler):
    def get(self, uid):

        g=self.settings['g']
        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(404, "uid %s not found"%uid)

        # Dispatch to specialised handlers
        if item['kind']=='Document':
            self.renderDocument(item)
        elif item['kind']=='Person':
            self.renderPerson(item)
        elif item['kind']=='Group':
            self.renderGroup(item)
        elif item['kind']=='Source':
            self.renderSource(item)
        elif item['kind']=='Missing':
            self.renderMissing(item)
        else:
            self.renderNode(item)


    def renderPerson(self, node):
        page = int(self.get_argument('page', default='1'))

        search.collectPersonInfo(node)
        counts = getYearCounts(node, "Author")
        if len(counts)>0:
            years = list(range(min(counts), max(counts)+1))
        else:
            years = []
        node['_papers_years'] = years
        node['var_papers_counts'] = [counts[y] for y in years]

        PAGE_SIZE = search.PAGE_SIZE

        # Collect documents by person
        docs = node.inN('e.kind = "Author"')
        # sort docs
        docs.sort(key=lambda x: x.get('date',[0])[0])

        node['_documents'] = pagefull(docs, page, PAGE_SIZE)

        for doc in node['_documents']:
            search.collectDocumentInfo(doc)

        neighbourhood = json.dumps(util.neighbouthooddata(NSet([node])))

        # top 5 coauthors
        #node.graph.fetch('(p0:Person)<-(n:Document)->(p1:Person)')


        pages = ceil(len(docs)/PAGE_SIZE)
        node['_pages'] = pages
        url = "/view/{}?tmp=1".format(node['uid'])
        self.render("view_person.html", title=util.defaultNodeLabel(node),
                    node=node, url=url, page=page,
                    )

    def renderDocument(self, node):
        page = int(self.get_argument('page', default='1'))

        g=self.settings['g']
        # Check to see if there are any modification to the groups
        # groupcmds = self.get_arguments('group')

        # if len(groupcmds)>0:
        #     util.runcommands(g,[node['uid']], groupcmds)

        search.collectDocumentInfo(node)

        #
        # Groups
        #
        groups = g.fetch('(n:Group)')
        groups.sort(key=lambda x:x['name'])
        currentgroups = [l['name'] for l in node['_groups']]
        possiblegroupcmds = []
        for group in groups:
            if group['name'] in currentgroups:
                possiblegroupcmds.append("-"+group['name'])
            else:
                possiblegroupcmds.append("+"+group['name'])

        #
        # Annotate
        #
        annots = g.fetch('[n:Document]',WHERE='n.data.annotate IS NOT NULL')
        folders = set()
        for an in annots:
            folders.add(an['annotate'])
        for fl in folders:
            possiblegroupcmds.append("~"+fl)


        #
        # Citations
        #
        citations = {}
        citations['in'] = node.inE('e.kind = "Cite"')
        # add some extra info to display
        for e in citations['in']:
            nn = e.start
            e['_citekey'] = nn.get('citekey', 'no-citekey')
            e['_citekind'] = nn['kind']
            if 'context' in e:
                e['_htmlcontext'] = augmentcontext( e['context'], node.get('citekey','unknowncitekey'), g )
            else:
                e['_htmlcontext'] = ""

        outcitations = set()
        for e in node.outE('e.kind = "Cite"'):
            if 'context' in e:
                for txt in augmentcontext( e['context'], node.get('citekey','unknowncitekey'), g ):
                    outcitations.add(txt)
        citations['out'] = outcitations

        #
        # References
        #
        if 'references' in node:
            for ref in node['references']:
                if 'doi' in ref:
                    doinode = g.fetch('[n]', WHERE='n.data.doi = :doi', doi=ref['doi']).one
                    if doinode is not None:
                        ref['_uid'] = doinode['uid']
        # TODO match on citekey (just need to check of author, year, and first-page and process author to get family name)
        # TODO move reference matching to edges and offline

        #
        # Bibtex
        #
        bibtex = toBibEntry(node)
        node['_bibtex']=bibtex

        url=''
        self.render("view_document.html", title=util.defaultNodeLabel(node),
                    node=node, url=url, page=page, possiblegroupcmds=possiblegroupcmds,
                    citations=citations,
                    )

    def renderGroup(self, node):
        page = int(self.get_argument('page', default='1'))
        search.collectGroupInfo(node)


        counts = getYearCounts(node, "In")
        if len(counts)>0:
            years = list(range(min(counts), max(counts)+1))
        else:
            years = []
        node['_papers_years'] = years
        node['var_papers_counts'] = [counts[y] for y in years]

        PAGE_SIZE = search.PAGE_SIZE

        # Collect documents by group
        docs = node.inN('e.kind = "In"')
        # sort docs
        docs.sort(key=lambda x: x.get('date',[0])[0])

        node['_documents'] = pagefull(docs, page, PAGE_SIZE)

        for doc in node['_documents']:
            search.collectDocumentInfo(doc)

        pages = ceil(len(docs)/PAGE_SIZE)
        node['_pages'] = pages


        # moreInfoGroup(node, page)
        url = "/view/{}?tmp=1".format(node['uid'])
        self.render("view_group.html", title=util.defaultNodeLabel(node),
                    node=node, url=url, page=page)

    def renderSource(self, node):
        page = int(self.get_argument('page', default='1'))

        search.collectSourceInfo(node)

        url=''
        self.render("view_source.html", title=util.defaultNodeLabel(node),
                    node=node, url=url, page=page)

    def renderMissing(self, node):
        page = int(self.get_argument('page', default='1'))

        search.collectMissingInfo(node)
        g=self.settings['g']

        # citations
        citations = {}
        citations['in'] = node.inE('e.kind = "Cite"')
        # add some extra info to display
        for e in citations['in']:
            nn = e.start
            e['_citekey'] = nn.get('citekey', 'no-citekey')
            e['_citekind'] = nn['kind']
            e['_htmlcontext'] = augmentcontext( e.get('context',''), node.get('citekey','unknowncitekey'), g )

        url=''
        self.render("view_missing.html", title=util.defaultNodeLabel(node),
                    node=node, url=url, page=page,
                    citations=citations,
                    )
       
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
