from math import ceil

import tornado.ioloop
import tornado.web
from tornado.options import options

from ook_core import ook
from ook_core.graphydb import Graph, NSet

from . import util

PAGE_SIZE = 25

def collectSourceInfo(n):

    # TODO subsumed in edit
    # n['var_count'] = n.inE('e.kind="From"', COUNT=True)

    return n

def collectGroupInfo(n):

    # TODO subsumed in edit
    # n['var_count'] = n.inE('e.kind="In"', COUNT=True)

    return n

def collectMissingInfo(n):

    # TODO subsumed in edit
    # n['var_count'] = n.inE('e.kind="Cite"', COUNT=True)

    return n

def collectPersonInfo(n):

    # TODO subsumed in edit
    # n['var_name'] = ' '.join(n.get('given',''))+' '+n.get('family','')
    # n['var_count'] = n.inE('e.kind="Author"', COUNT=True)

    return n


def collectDocumentInfo(n):

    ans = n.outN('e.kind=="Author"', ORDER='e.data.order')
    # for an in ans:
    #     author_name = ' '.join(an.get('given',[]))+' '+an.get('family','')
    #     paper_count = an.inE('e.kind="Author"', COUNT=True)
    #     an['var_name'] = author_name
    #     an['var_count'] = paper_count
    n['_authors'] = ans

    # n['var_ref'] = ook.formatReference(n)

    # n['var_icon']='Unknown.svg'
    files = n.outN('n.kind=="File"', ORDER='e.data.order')

    # look for annotated versions
    # for f in files:
    #     af = f.outN('e.kind = "Annotated"').one
    #     if af is not None:
    #         f['var_annotuid']=af['uid']


    # if len(files)>0:
    #     # Base icons etc on first file
    #     f = files[0]
    #     n['var_fileuid']=f['uid']
    #     if 'var_annotuid' in f:
    #         n['var_annotuid']=f['var_annotuid']

    #     pages = f.get('pages',0)
    #     if n['type']=='preprint':
    #         if pages <=5:
    #             n['var_icon']='Preprint1.svg'
    #         elif pages <=10:
    #             n['var_icon']='Preprint2.svg'
    #         elif pages <=15:
    #             n['var_icon']='Preprint3.svg'
    #         else:
    #             n['var_icon']='Preprint4.svg'
    #     elif n['type']=='article':
    #         if pages <=5:
    #             n['var_icon']='Paper1.svg'
    #         elif pages <=10:
    #             n['var_icon']='Paper2.svg'
    #         elif pages <=15:
    #             n['var_icon']='Paper3.svg'
    #         else:
    #             n['var_icon']='Paper4.svg'
    #     elif n['type']in ['book','thesis']:
    #         n['var_icon']='Book.svg'
    # else:
    #     n['var_icon']='None.svg'
    #     n['var_fileuid']=''
    n['_files'] = files


    groups = n.outN('n.kind="Group"')
    # for group in groups:
    #     group_count =  group.inE(COUNT=True)
    #     group['var_count'] = group_count
    n['_groups'] = groups

    return n

sortorders = {'MD':'n.data.mtime ASC',
              'MDR':'n.data.mtime DESC',
              'PD':' json_extract(n.data.date, "$[0]") ASC',
              'PDR':'json_extract(n.data.date, "$[0]") DESC',
              'FA':' n.data.family ASC',
              'FAR':'n.data.family DESC',
              'NAR':' n.data.name COLLATE NOCASE ASC',
              'NA':'n.data.name COLLATE NOCASE DESC',
              'TIR':' n.data.title COLLATE NOCASE ASC',
              'TI':'n.data.title COLLATE NOCASE DESC',
              'CK':' n.data.citekey ASC',
              'CKR':'n.data.citekey DESC',
              'DEFAULT':'n.data.mtime ASC',
}
collections = {
    'D':'(n:Document)',
    'P':'(n:Person)',
    'G':'(n:Group)',
    'S':'(n:Source)',
    'M':'(n:Missing)',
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

class Handler(util.BaseHandler):
    def get(self):
        # assume defaults for all controls
        g=self.settings['g']

        query = self.get_argument('query', default='')
        collection = self.get_argument('collection', default='D')
        sort = self.get_argument('sort', default='MDR')
        page = self.get_argument('page', default='1')
        page=int(page)

        items, N = search(g, query, collection=collection, sort=sort, page=page)

        # results retured may be of mixed type
        currentgroupnodes = NSet()

        # Add extra info
        for item in items:
            if item['kind']=='Document':
                collectDocumentInfo(item)
                currentgroupnodes |= item.outN('n.kind="Group"')
            elif item['kind']=='Person':
                collectPersonInfo(item)
            elif item['kind']=='Group':
                collectGroupInfo(item)
            elif item['kind']=='Missing':
                collectMissingInfo(item)
            elif item['kind']=='Source':
                collectSourceInfo(item)

        # TODO write with set operations?
        possiblegroupcmds = []
        if len(currentgroupnodes)>0:
            groups = g.fetch('(n:Group)')
            groups.sort(key=lambda x:x['name'])
            currentgroups = [l['name'] for l in currentgroupnodes]
            for group in groups:
                if group['name'] in currentgroups:
                    possiblegroupcmds.append("-"+group['name'])
                else:
                    possiblegroupcmds.append("+"+group['name'])


        pages = ceil(N/PAGE_SIZE)
        url = "/?collection={}&sort={}&query={}".format(collection, sort, query)

        self.render("search.html", title="this is search",
                    items=items, pages=pages, page=page,
                    query=query, collection=collection, sort=sort, url=url,
                    possiblegroupcmds=possiblegroupcmds)

    def post(self):
        pass
