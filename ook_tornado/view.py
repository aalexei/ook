import tornado.ioloop
import tornado.web

from collections import Counter
from . import search, util

def moreInfoGroup(n):
    papers = n.inN('e.data.kind=="In"')
    counts = Counter([y[0] for y in papers.get('date') if isinstance(y, list) and isinstance(y[0], int)])
    years = list(range(min(counts), max(counts)+1))
    n['_papers_years'] = years
    n['var_papers_counts'] = [counts[y] for y in years]
    return n

def moreInfoPerson(n):
    papers = n.inN('e.data.kind=="Author"')
    counts = Counter([y[0] for y in papers.get('date') if isinstance(y, list) and isinstance(y[0], int)])
    years = list(range(min(counts), max(counts)+1))
    n['_papers_years'] = years
    n['var_papers_counts'] = [counts[y] for y in years]
    return n

class Handler(tornado.web.RequestHandler):
    def get(self, uid):
        g=self.settings['g']

        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        if item['kind']=='Document':
            search.collectDocumentInfo(item)
        elif item['kind']=='Person':
            search.collectPersonInfo(item)
            moreInfoPerson(item)
        elif item['kind']=='Group':
            search.collectGroupInfo(item)
            moreInfoGroup(item)
        elif item['kind']=='Source':
            search.collectSourceInfo(item)

        self.render("view_{}.html".format(item['kind'].lower()), title=util.defaultLabel(item), item=item)
