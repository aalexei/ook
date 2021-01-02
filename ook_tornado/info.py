import tornado.ioloop
import tornado.web
import json
from . import util

class Handler(util.BaseHandler):
    def get(self):

        g=self.settings['g']

        # do some processing for the graphs
        stats = g.stats
        nl, nv = zip(*(stats['Node kinds'].items()))
        nl = json.dumps(nl)
        nv = json.dumps(nv)
        el, ev = zip(*(stats['Edge kinds'].items()))
        el = json.dumps(el)
        ev = json.dumps(ev)

        self.render("info.html", title="DB info", stats=stats, nodevalues=nv, nodelabels=nl, edgevalues=ev, edgelabels=el )
