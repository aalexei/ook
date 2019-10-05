import os, sys
from pathlib import Path

import tornado.ioloop
import tornado.web
from tornado.options import define, options, parse_command_line
from ook_tornado import search, info, view, edit, uimodules

from ook_core.graphydb import Graph


class HelpHandler(tornado.web.RequestHandler):
    def get(self):
        self.render("ook_tornado/help.html")


define("db", help="Path to ook DB directory")
define("port", default=8888, help="port to listen on")

def makeApp(g):
    return tornado.web.Application([
        (r"/", search.Handler),
        (r"/info", info.Handler),
        (r"/help", HelpHandler),
    ],
        static_path=os.path.join(os.path.dirname(__file__), "ook_tornado/static"),
        ui_modules= uimodules,

        # for debugging:
        autoreload=True,
        serve_traceback=True,
        compiled_template_cache=False,

        g=g,
    )

if __name__ == "__main__":
    parse_command_line()
    dbdirpath = Path(options.db).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exit')

    g = Graph((dbdirpath/"graph.db").as_posix())

    app = makeApp(g)
    app.listen(options.port)
    tornado.ioloop.IOLoop.current().start()
