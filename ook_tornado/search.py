import tornado.ioloop
import tornado.web
from tornado.options import options

from ook_core import ook
from ook_core.graphydb import Graph

PAGE_SIZE = 15

def search(query=None, collection="Document", sort="MDR", page=0):
    items = []
    return items

class Handler(tornado.web.RequestHandler):
    def get(self):
        # assume defaults for all controls
        g=self.settings['g']

        items = [
            {'title':'This is a long meaningless title',
             'authors':[{'name':'Bob C Jones'},{'name':'A. Smith'}],
             'groups':[],
             'kind':'Document',
             'ref':'<i>Phys. Rev. A</i> <b>43</b>, 23455 (1978)'},
            {'title':'What I did last summer',
             'authors':[{'name':'Anne Coult'}],
             'groups':['Quantum','Physics'],
             'kind':'Document',
             'ref':'<i>Phys. Rev. D</i> <b>43</b>, 23 (2005)'},
            {'title':'Yay!',
             'authors':[{'name':'K West'}, {'name':'B Somalle'}, {'name':'Rand Tooe'}, {'name':'J West'}],
             'groups':['MyGroup'],
             'kind':'Document',
             'ref':'<i>New J. Phys</i> <b>12</b>, 25 (2001)'},
        ]

        self.render("search.html", title="this is search", items=items, text=g.path)

    def post(self):
        pass
