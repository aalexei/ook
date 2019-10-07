from math import ceil

import tornado.ioloop
import tornado.web
from tornado.options import options

from ook_core import ook
from ook_core.graphydb import Graph

from . import util

PAGE_SIZE = 15

# def collectSourceInfo(n):

#     title = n.get('title','???')

#     paper_count = n.inE('e.kind="From"', COUNT=True)

#     return dbc.ListGroupItem([
#         dbc.ListGroupItemHeading([
#             html.A(title, href="/view/{}".format(n['uid']), target="_blank"),
#             ' ',
#             dbc.Badge(paper_count, color="info", className="mr-1"),
#                                  ]),
#     ])

# def collectGroupInfo(n):

#     title = n.get('name','???')

#     paper_count = n.inE('e.kind="In"', COUNT=True)

#     return dbc.ListGroupItem([
#         dbc.ListGroupItemHeading([
#             html.A(title, href="/view/{}".format(n['uid']), target="_blank"),
#             ' ',
#             dbc.Badge(paper_count, color="info", className="mr-1"),
#                                  ]),
#     ])

# def collectPersonInfo(n):

#     given = ' '.join(n['given'])

#     title = "{} {}".format(given, n['family'])

#     paper_count = n.inE('e.kind="Author"', COUNT=True)

#     return dbc.ListGroupItem([
#         dbc.ListGroupItemHeading([
#             html.A(title, href="/view/{}".format(n['uid']), target="_blank"),
#             ' ',
#             dbc.Badge(paper_count, color="info", className="mr-1"),
#                                  ]),
#     ])

def collectDocumentInfo(n):

    ans = n.outN('e.kind=="Author"', ORDER='e.data.order')
    for an in ans:
        author_name = ' '.join(an['given'])+' '+an['family']
        paper_count = an.inE('e.kind="Author"', COUNT=True)
        an['_name'] = author_name
        an['_count'] = paper_count
    n['_authors'] = ans

    n['_ref'] = util.formatReference(n)

    n['_icon']='Unknown.svg'
    files = n.outN('n.kind=="File"', ORDER='e.data.order')
    if len(files)>0:
        f = files[0]
        n['_fileuid']=f['uid']
        pages = f['pages']
        if n['type']=='preprint':
            if pages <=5:
                n['_icon']='Preprint1.svg'
            elif pages <=10:
                n['_icon']='Preprint2.svg'
            elif pages <=15:
                n['_icon']='Preprint3.svg'
            else:
                n['_icon']='Preprint4.svg'
        elif n['type']=='article':
            if pages <=5:
                n['_icon']='Paper1.svg'
            elif pages <=10:
                n['_icon']='Paper2.svg'
            elif pages <=15:
                n['_icon']='Paper3.svg'
            else:
                n['_icon']='Paper4.svg'
        elif n['type']=='book':
            n['_icon']='Book.svg'
    else:
        n['_icon']='None.svg'
        n['_fileuid']=''
    n['_files'] = files


    groups = n.outN('n.kind="Group"')
    for group in groups:
        group_count =  group.inE(COUNT=True)
        group['_count'] = group_count
    n['_groups'] = groups

    return n

sortorders = {'MD':'n.data.mtime ASC',
              'MDR':'n.data.mtime DESC',
              'PD':'n.data.year ASC',
              'PDR':'n.data.year DESC',
              'DEFAULT':'n.data.mtime',
}
collections = {
    'D':'(n:Document)',
    'P':'(n:Person)',
    'G':'(n:Group)',
    'S':'(n:Source)',
    'DEFAULT':'(n:Document)',
}

def search(g, query='', collection="D", sort="MDR", page=1):

    collectionchain = collections.get(collection, collections['DEFAULT'])
    sortorder = sortorders.get(sort, sortorders['DEFAULT'])

    if len(query)>0:
        N = g.fetch(collectionchain, n_fts=query, COUNT=True)
        # documents, snippet = g.fetch('[n:Document,context]', n_fts=search, context='snippet()',
        #                     LIMIT=PAGE_SIZE, OFFSET=PAGE_SIZE*(current_page-1), ORDER=order)
        items = g.fetch(collectionchain, n_fts=query,
                            LIMIT=PAGE_SIZE, OFFSET=PAGE_SIZE*(page-1), ORDER=sortorder)
    else:
        N = g.fetch(collectionchain, COUNT=True)
        items = g.fetch(collectionchain,
                            LIMIT=PAGE_SIZE, OFFSET=PAGE_SIZE*(page-1), ORDER=sortorder)

    return items, N

class Handler(tornado.web.RequestHandler):
    def get(self):
        # assume defaults for all controls
        g=self.settings['g']

        query = self.get_argument('query', default='')
        collection = self.get_argument('collection', default='')
        sort = self.get_argument('sort', default='')
        page = self.get_argument('page', default='1')
        page=int(page)

        items, N = search(g, query, collection=collection, sort=sort, page=page)

        # Add extra info
        for item in items:
            if item['kind']=='Document':
                collectDocumentInfo(item)

        pages = ceil(N/PAGE_SIZE)
        url = "/?collection={}&sort={}&query={}".format(collection, sort, query)

        self.render("search.html", title="this is search",
                    items=items, pages=pages, page=page,
                    query=query, collection=collection, sort=sort, url=url)

    def post(self):
        pass
