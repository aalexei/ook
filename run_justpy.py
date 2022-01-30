#!/usr/bin/env python3
import os, sys, socket, json
from pathlib import Path
import justpy as jp
import argparse, logging
import time
import asyncio
import starlette

from ook_core.ook import OokGraph
from ook_core.eek import collectEeks

from ook_juspy.graph import graph_stylesheet
from ook_juspy.info import info
from ook_juspy.search import search
from ook_juspy.view import view, servepdf
from ook_juspy.graph import graph
from ook_juspy.api import api
from ook_juspy.base import syncAnnotations
from ook_juspy.user import login, logout
# logging.basicConfig(
#     format='%(levelname)s:%(message)s',
#     level=logging.INFO,
#     )


#jp.app.routes.insert(0, starlette.routing.Route('/file/{uid}', servepdf))

async def background_tasks():
    while True:
        await asyncio.sleep(20)
        logging.info("Bacground tasks running...")
        syncAnnotations()
        #jp.run_task(wp.update())

async def background_init():
    jp.run_task(background_tasks())
# jp.Route('/', lambda request: SearchPage(dark=True).run(request))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run Ook reference manager')

    parser.add_argument("dbfile", nargs='?',  help='DB file')
    parser.add_argument("-v",  action='store_true', help="be verbose")

    args = parser.parse_args()

    dbdirpath = Path(args.dbfile).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exit')

    G = OokGraph((dbdirpath/"graph.db").as_posix())
    collectEeks(G.ookeekdir)
    jp.app.state.G = G

    config = starlette.config.Config('justpy.env')
    annotatebasepath = Path(config('ANNOTATEBASEPATH')).expanduser().resolve()
    annotatepath = annotatebasepath/G.dbname
    jp.app.state.annotatepath = annotatepath
    if not annotatepath.exists():
        annotatepath.mkdir(parents=True)

    jp.app.state.sessions = {}

    jp.justpy(startup=background_init)
