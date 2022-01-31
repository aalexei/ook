#!/usr/bin/env python
import os, sys
from pathlib import Path

import tornado.ioloop
import tornado.web
from tornado.options import define, options, parse_command_line
from ook_tornado import search, info, view, edit, uimodules, util, ip, graph, webdav, check

#from ook_core.graphydb import Graph
from ook_core.ook import OokGraph
from ook_core.eek import collectEeks

import logging
log = logging.getLogger("tornado.general")

logging.basicConfig(level=logging.DEBUG)

#define("db", help="Path to ook DB directory")
define("port", default=8000, help="port to listen on")

class My404Handler(util.BaseHandler):
    # Override prepare() instead of get() to cover all possible HTTP methods.
    def prepare(self):
        self.set_status(404)
        self.render("ook_tornado/404.html")

def makeApp(g):
    return tornado.web.Application([
        (r"/", search.Handler),
        (r"/webdav/.*", webdav.WebDavHandler),
        (r"/view/(\w+)", view.Handler),
        (r"/citekey/json/(\w+)", view.CiteToJSONHandler),
        (r"/citekey/(\w+)", view.CiteHandler),
        (r"/graph/nn/(\w+)", graph.NnHandler),
        (r"/graph", graph.Handler),
        (r"/command", edit.CommandHandler),
        (r"/edit/(\w+)", edit.Handler),
        (r"/info", info.Handler),
        (r"/check", check.Handler),
        (r"/ip", ip.Handler),
        (r"/help", util.HelpHandler),
        (r"/file/(\w+)", util.ReadFileHandler, {'path':(Path(g.path).parent/"Files").as_posix(),'g':g}),
    ],
        static_path=os.path.join(os.path.dirname(__file__), "ook_tornado/static"),
        ui_modules= uimodules,

        # TODO errors not getting handled properly
        default_handler_class=My404Handler,

        # for debugging:
        autoreload=True,
        serve_traceback=True,
        compiled_template_cache=False,

        g=g,
    )

if __name__ == "__main__":
    args = parse_command_line()
    dbdirpath = Path(args[0]).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exit')

    g = OokGraph((dbdirpath/"graph.db").as_posix())

    collectEeks(g.ookeekdir)
    app = makeApp(g)
    app.listen(options.port)
    print(f'Listening on port {options.port}')
    tornado.ioloop.IOLoop.current().start()
