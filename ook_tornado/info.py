import tornado.ioloop
import tornado.web

class Handler(tornado.web.RequestHandler):
    def get(self):

        g=self.settings['g']

        self.render("info.html", title="DB info", stats=g.stats)
