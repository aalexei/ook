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

# some of these imports are there to trigger the routes
from ook_juspy.graph import graph_stylesheet
from ook_juspy.info import info
from ook_juspy.search import search
from ook_juspy.view import view, servepdf
from ook_juspy.graph import graph
from ook_juspy.api import api
from ook_juspy.base import syncAnnotations, login, scanInbox
# from ook_juspy.user import login
# logging.basicConfig(
#     format='%(levelname)s:%(message)s',
#     level=logging.INFO,
#     )



#jp.app.routes.insert(0, starlette.routing.Route('/file/{uid}', servepdf))

async def background_tasks():
    # This seems to run in a separate thread?
    # Need to vollect the Eeks here too or they are not registered.
    collectEeks(G.ookeekdir)
    while True:
        await asyncio.sleep(20)
        logging.info("Background tasks running...")
        await syncAnnotations()
        await scanInbox()
        #jp.run_task(wp.update())

async def background_init():
    jp.run_task(background_tasks())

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

    #config = starlette.config.Config('justpy.env')
    #
    # Where to store files for annotaion (usually a shared drive)
    #
    annotatebasepath = Path(jp.config('ANNOTATEBASEPATH')).expanduser().resolve()
    annotatepath = annotatebasepath/G.dbname
    jp.app.state.annotatepath = annotatepath
    if not annotatepath.exists():
        annotatepath.mkdir(parents=True)

    #
    # Which folder to scan for incomming files
    #
    inboxpath = Path(jp.config('INBOXPATH')).expanduser().resolve()
    inboxpath = inboxpath/G.dbname
    jp.app.state.inboxpath = inboxpath
    if not inboxpath.exists():
        inboxpath.mkdir(parents=True)

    #
    # Path of Trash (where to put files after importing)
    #
    trashpath = Path("~/.Trash").expanduser().resolve()
    # trashpath = trashpath/G.dbname
    jp.app.state.trashpath = trashpath
    if not trashpath.exists():
        trashpath.mkdir(parents=True)

    jp.app.state.sessions = {}

    jp.justpy(startup=background_init)
