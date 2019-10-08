import tornado.ioloop
import tornado.web

from . import search, util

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
        elif item['kind']=='Group':
            search.collectGroupInfo(item)
        elif item['kind']=='Source':
            search.collectSourceInfo(item)

        self.render("view_{}.html".format(item['kind'].lower()), title=util.defaultLabel(item), item=item)
