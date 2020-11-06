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
        page = self.get_argument('page', default='1')
        page=int(page)

        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        groupcmds = self.get_arguments('group')

        groups = item.outN('e.kind == "In"')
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

        url=''
        if item['kind']=='Document':
            search.collectDocumentInfo(item)

            groups = g.fetch('(n:Group)')
            groups.sort(key=lambda x:x['name'])
            currentgroups = [l['name'] for l in item['var_groups']]
            possiblegroupcmds = []
            for group in groups:
                if group['name'] in currentgroups:
                    possiblegroupcmds.append("-"+group['name'])
                else:
                    possiblegroupcmds.append("+"+group['name'])


        elif item['kind']=='Person':
            search.collectPersonInfo(item)
            moreInfoPerson(item, page)
            url = "/view/{}?tmp=1".format(item['uid'])
        elif item['kind']=='Group':
            search.collectGroupInfo(item)
            moreInfoGroup(item, page)
            url = "/view/{}?tmp=1".format(item['uid'])
        elif item['kind']=='Source':
            search.collectSourceInfo(item)

        self.render("view_{}.html".format(item['kind'].lower()), title=util.defaultLabel(item),
                    mainitem=item, url=url, page=page, possiblegroupcmds=possiblegroupcmds)
