import tornado.ioloop
import tornado.web

class Handler(tornado.web.RequestHandler):
    def get(self):
        self.render("view.html", title="Item view")
