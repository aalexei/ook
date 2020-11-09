#!/usr/bin/env python3
import os, sys, shutil
from pathlib import Path
import argparse, pprint
from ook_core.ook import OokGraph, addDocumentNodeFromFile, matchPerson, matchSource, addFile
from ook_core.eek import collectEeks
import logging

ANNOTATEPATH = Path("~/Library/Mobile Documents/com~apple~CloudDocs/annotate/").expanduser()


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


def autocitekey(node):

    if 'citekey' in node:
        citekey = node['citekey']
    else:
        year = node.get('date', [0])[0]
        try:
            author = node.get('author', [{'family':''}])[0]['family'].lower()
        except:
            author = ''

        num = ''
        for k in ['articleid', 'preprintid', 'startpage']:
            if k in node:
                num = ''.join(x for x in node[k] if x.isalnum())
                break

        citekey = "{}{}{}".format(year, author, num)

    return citekey


def sync_annotate(path):
    '''
    Synchronise files for annotation
    '''

    gpath = path/"graph.db"

    if not gpath.exists():
        raise Exception('db does not exit')

    g = OokGraph(gpath.as_posix())

    if not ANNOTATEPATH.exists():
        ANNOTATEPATH.mkdir()

    annotfiles = {}
    for af in ANNOTATEPATH.glob('*.pdf'):
        uid = af.stem.split("_")[-1]
        annotfiles[uid] = {'annot-path': af}

    # grab list of nodes marked for annotation
    nodes = g.fetch('(gn:Group) <(e)- [n:Document]', WHERE='gn.data.name = "annotate"')
    for node in nodes:
        for f in node.outN('e.kind = "Attached"'):
            # Is there already an annotation document?
            a = f.outN('e.kind = "Annotated"').one
            if a is None:
                # create a copy of the file to be annotated
                # and set 'a' to that copy node
                logging.debug("Creating a copy of the file to annonate")
                filepath = g.filepath(f)
                out = addFile(g, filepath)
                if out['status'] != 'error':
                    # N.B. ignore warning that file exists in DB (we just made a copy so of course it does)
                    a = out['node']
                else:
                    logging.warn("Unable to add annotation copy, error %s", out['error'])
                g.Edge(f,'Annotated',a).save()

            apath = g.filepath(a)

            if a['uid'] not in annotfiles:
                # In DB but not in annot-dir: copy to annot-dir
                title = ''.join(x for x in node.get('title','Unknown Title').title() if x.isalnum())
                name = "{}_{}_{}{}".format(autocitekey(node), title, a['uid'], apath.suffix)
                logging.info("Exporting: %s", name)
                shutil.copyfile(apath, ANNOTATEPATH/name)
            else:
                # In DB and in annot-dir: copy to DB overwriting
                # (annot-dir version may have annotations)
                # TODO: update hashes and meta info
                ap = Path(annotfiles[a['uid']]['annot-path'])
                if apath.stat().st_size != ap.stat().st_size:
                    shutil.copyfile(ap, apath)
                    logging.info("Importing: %s", ap.name )
                else:
                    logging.info("Unchanged: %s", ap.name)

            # File dealt with
            annotfiles[a['uid']] = {'sync':True}

    for af,v in annotfiles.items():
        if 'sync' not in v:
            # Not in DB but in  annot-dir: delete annot-dir file (it's been removed from annotation group)
            logging.info(" Deleting: %s", v['annot-path'].name)
            v['annot-path'].unlink()
            # TODO check to see if there are changes?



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

    parser_annotate = sub.add_parser('annotate', help='Sync files to annotate')
    parser_annotate.add_argument('dbpath', nargs='?', help='path to ook database', type=Path)

    args=parser.parse_args()
    # print(args)


    if args.cmd=='createdb':
        createdb(args.dbpath)
    elif args.cmd == 'info':
        info(args.dbpath)
    elif args.cmd == 'add':
        add(args.dbpath, args.filepaths)
    elif args.cmd == 'annotate':
        sync_annotate(args.dbpath)
