#!/usr/bin/env python3
import os, sys, socket, json
from pathlib import Path
import justpy as jp
import argparse, logging
import time
import asyncio
import starlette

logger = logging.getLogger()
handler = logging.FileHandler('/tmp/ook.log')
formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)

from ook_core.ook import OokGraph
from ook_core.eek import collectEeks

# some of these imports are there to trigger the route registration
from ook_juspy.graph import graph_stylesheet
from ook_juspy.info import info
from ook_juspy.search import search
from ook_juspy.view import view, servePdf
from ook_juspy.graph import graph
from ook_juspy.api import citekey, detail
from ook_juspy.base import syncAnnotations, login, scanInbox



async def backgroundTasks():
    while True:
        await asyncio.sleep(20)
        logging.info("Background tasks running...")
        await syncAnnotations()
        await scanInbox()

async def backgroundInit():
    jp.run_task(backgroundTasks())

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run Ook reference manager')

    parser.add_argument("dbfile", nargs='?',  help='DB file')
    parser.add_argument("-v",  action='store_true', help="be verbose")

    args = parser.parse_args()

    dbdirpath = Path(args.dbfile).expanduser().resolve()
    if not dbdirpath.exists():
        raise Exception('db does not exist')

    G = OokGraph((dbdirpath/"graph.db").as_posix())
    collectEeks(G.ookeekdir)
    jp.app.state.G = G

    #config = starlette.config.Config('justpy.env')
    #
    # Where to store files for annotaion (usually a shared drive)
    #
    # annotatebasepath = Path(jp.config('ANNOTATEBASEPATH')).expanduser().resolve()
    # annotatepath = annotatebasepath/G.dbname
    annotatepath = dbdirpath/'ANNOTATE'
    jp.app.state.annotatepath = annotatepath
    if not annotatepath.exists():
        raise Exception('Missing ANNOTATE dir in database')
        # annotatepath.mkdir(parents=True)

    #
    # Which folder to scan for incomming files
    #
    # inboxpath = Path(jp.config('INBOXPATH')).expanduser().resolve()
    # inboxpath = inboxpath/G.dbname
    inboxpath = dbdirpath/'INBOX'
    jp.app.state.inboxpath = inboxpath
    if not inboxpath.exists():
        raise Exception('Missing INBOX dir in database')
        # inboxpath.mkdir(parents=True)

    #
    # Path of Trash (where to put files after importing)
    #
    trashpath = dbdirpath/'TRASH'
    # trashpath = Path("~/.Trash").expanduser().resolve()
    # trashpath = trashpath/G.dbname
    jp.app.state.trashpath = trashpath
    if not trashpath.exists():
        trashpath.mkdir(parents=True)

    logging.info(f'INBOX: {inboxpath}')
    logging.info(f'ANNOTATE: {annotatepath}')
    logging.info(f'TRASH: {trashpath}')

    jp.app.state.sessions = {}

    jp.justpy(startup=backgroundInit)
