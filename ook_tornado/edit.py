import tornado.ioloop
import tornado.web
from ook_core import ook
from . import util

class Handler(tornado.web.RequestHandler):
    def get(self, uid):
        g=self.settings['g']

        item = g.getuid(uid)
        if item is None:
            raise tornado.web.HTTPError(status_code=404, log_message="uid %s not found"%uid)

        content = ook.unparse(item)
        label = util.defaultLabel(item)

        self.render("edit.html", item=item, content=content, label=label)
