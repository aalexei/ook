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

        self.render("search.html", title="this is search", items=[], text=g.path)

    def post(self):
        pass
