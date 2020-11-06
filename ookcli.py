#!/usr/bin/env python3
import os, sys
from pathlib import Path
import argparse, pprint
from ook_core.ook import OokGraph, addDocumentNodeFromFile, matchPerson, matchSource
from ook_core.eek import collectEeks
import logging

logging.basicConfig(level=logging.DEBUG)

def createdb(path):
    '''
    Create an empty database at path location
    path should not exist and filename should have suffix .ook
    '''
    if path.exists():
        raise Exception("Path already exists!")

    if path.suffix != ".ook":
        raise Exception("Database should have .ook extension")

    # Make the database file structure
    path.mkdir()
    (path/"Files").mkdir()
    dbpath = Path(path)/"graph.db"
    OokGraph(dbpath.as_posix())


def info(path):
    '''
    Get infoo and stats for the database at path
    '''
    gpath = path/"graph.db"

    if not gpath.exists():
        raise Exception('db does not exit')

    g = OokGraph(gpath.as_posix())
    pprint.pprint(g.stats)


def add(dbdirpath, filepaths):

    dbpath = dbdirpath/"graph.db"

    if not dbpath.exists():
        raise Exception('db {} does not exist'.format(dbpath))

    gpath = dbdirpath/"graph.db"
    g = OokGraph(gpath.as_posix())

    # Make sure we've collected the eeks
    collectEeks(g.ookeekdir)

    for filepath in filepaths:
        if not filepath.exists():
            logging.warn('file {} does not exist, skipping'.format(filepath))
            continue

        result = addDocumentNodeFromFile(g, filepath)

        if result['status'] != 'error':
            dnode = result['document']
        else:
            logging.warn('Error occured, skipping %s (%s)',filepath, result['error'] )
            continue
            # print(dnode.data)

        # TODO Find/Add Person Nodes with links
        authors = dnode.get('author',[])
        for a,author in enumerate(authors):
            # Search on family and given, link is match otherwise create new
            person = matchPerson(g, author)
            if person is None:
                person = g.Node('Person', **author).save()
                logging.debug('Created Person %s (%s)', person['uid'], person['family'])
            g.Edge(dnode, 'Author', person, order=a).save()


        # TODO Find/Add source Node with links
        # Link in source (journal, publisher, institution)
        # base it on name field only
        # copy across other fields (e.g. location, short etc) if new
        if 'source' in dnode:
            source = matchSource(g, dnode['source'])
            if source is None:
                source =  g.Node('Source', **dnode['source']).save()
                logging.debug('Created Source %s (%s)', source['uid'], source['name'])
            g.Edge(dnode, 'From', source).save()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(help='sub-command help', dest="cmd")

    parser_create = sub.add_parser('createdb', help='Create empty ook database')
    parser_create.add_argument('dbpath', nargs='?', help='path for ook database', type=Path)

    parser_info = sub.add_parser('info', help='Print info about Ook database')
    parser_info.add_argument('dbpath', nargs='?', help='path to ook database', type=Path)

    parser_add = sub.add_parser('add', help='Add file to Ook database')
    parser_add.add_argument('dbpath', nargs='?', help='path to ook database',type=Path)
    parser_add.add_argument('filepaths', nargs='+', help='files to add Ook', type=Path)
    args=parser.parse_args()
    # print(args)


    if args.cmd=='createdb':
        createdb(args.dbpath)
    elif args.cmd == 'info':
        info(args.dbpath)
    elif args.cmd == 'add':
        add(args.dbpath, args.filepaths)
