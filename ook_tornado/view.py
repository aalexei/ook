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

        data = {'citekey':citekey, 'title':'Unknown', 'names':'', 'ref':''}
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

