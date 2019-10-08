import tornado.ioloop
import tornado.web

class Handler(tornado.web.RequestHandler):
    def get(self, uid):
        self.render("edit.html", title="Item edit")
