#!/usr/bin/env python3
import os, sys, shutil
from pathlib import Path
import argparse, pprint
from ook_core.ook import OokGraph, addDocumentNodeFromFile, \
    addFile, addFileStats, hashFile, linkOrCreatePeople, linkOrCreateSource, \
    linkOrCreateGroups, strip_nonalnum, makeCitekey, fileInspection, copyUserKeys
from ook_core.eek import collectEeks

import logging

ANNOTATEBASEPATH = Path("~/Library/Mobile Documents/com~apple~CloudDocs/annotate/").expanduser()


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


def add(dbdirpath, filepaths, groups):

    dbpath = dbdirpath/"graph.db"

    if not dbpath.exists():
        raise Exception('db {} does not exist'.format(dbpath))

    gpath = dbdirpath/"graph.db"
    g = OokGraph(gpath.as_posix())

    # Make sure we've collected the eeks
    collectEeks(g.ookeekdir)

    for filepath in filepaths:
        if not filepath.exists():
            logging.warning('file {} does not exist, skipping'.format(filepath))
            continue

        result = addDocumentNodeFromFile(g, filepath)

        if result['status'] != 'error':
            dnode = result['document']
        else:
            logging.warning('Error occured, skipping %s (%s)',filepath, result['error'] )
            continue
            # print(dnode.data)

        linkOrCreatePeople(dnode)
        linkOrCreateSource(dnode)
        linkOrCreateGroups(dnode, groups)

def attach(dbpath, itemid, filepath):
    '''
    Attach a file to an existing item as supplementary material
    '''

    gpath = dbpath/"graph.db"

    if not gpath.exists():
        raise Exception('db does not exit')

    g = OokGraph(gpath.as_posix())
    # Make sure we've collected the eeks
    collectEeks(g.ookeekdir)

    dnode = g.getuid(itemid)
    if dnode is None:
        raise Exception('uid "{}" does not exist in {}'.format(itemid,dbpath))
    if dnode['kind'] != "Document":
        raise Exception('Node is of kind "{}" not "Document"'.format(dnode['kind']))

    if not filepath.exists():
        raise Exception('file does not exist: "{}"'.format(filepath))

    result = addFile(g, filepath)

    if result['status'] == 'error':
        raise Exception('got error on adding file: %s"'%result['error'])
    elif result['status'] == 'exists':
        raise Exception('The file is already in the database')
    else:
        fnode = result['node']
        fnode['role'] = 'Suplemental'

    result = fileInspection(fnode)
    copyUserKeys(result['data'], fnode)
    fnode.save()

    order = 0
    for e in dnode.outE('e.kind = "Attached"'):
        order = max(order, e.get('order',0))

    g.Edge(dnode,'Attached',fnode, order=order+1).save()

    logging.info("Attached file")
       
def sync_annotate(path):
    '''
    Synchronise files for annotation
    '''

    gpath = path/"graph.db"

    if not gpath.exists():
        raise Exception('db does not exit')

    g = OokGraph(gpath.as_posix())

    ANNOTATEPATH = ANNOTATEBASEPATH/path.stem
    if not ANNOTATEPATH.exists():
        ANNOTATEPATH.mkdir(parents=True)

    annotfiles = {}
    for af in ANNOTATEPATH.glob('*.pdf'):
        uid = af.stem.split("_")[-1]
        annotfiles[uid] = {'annot-path': af}

    # grab list of nodes marked for annotation
    nodes = g.fetch('(gn:Group) <(e)- [n:Document]', WHERE='gn.data.name = "annotate"')
    for node in nodes:
        for fnode in node.outN('e.kind = "Attached"'):
            # Is there already a copy to hold annotations?
            afnode = fnode.outN('e.kind = "Annotated"').one
            if afnode is None:
                # create a copy of the file to be annotated
                # and set afnode to that copy node
                logging.debug("Creating a copy of the file to annonate")
                fpath = g.filepath(fnode)
                # copy filenode under new uid
                out = addFile(g, fpath, allow_duplicates=True)
                if out['status'] == 'error':
                    logging.warning("Unable to add annotation copy, error %s", out['error'])
                    continue

                afnode = out['node']
                g.Edge(fnode,'Annotated',afnode).save()

            afpath = g.filepath(afnode)

            if afnode['uid'] not in annotfiles:
                # In DB but not in annot-dir: copy to annot-dir
                # Filname: <citekey>_<CamelCaseTitle>_<uid><suffix>
                title = strip_nonalnum( node.get('title','Unknown Title').title() )
                citekey = node.get('citekey', makeCitekey(node))
                name = "{}_{}_{}{}".format(citekey, title, afnode['uid'], afpath.suffix)
                logging.info("Exporting: %s", name)
                shutil.copyfile(afpath, ANNOTATEPATH/name)
            else:
                # In DB and in annot-dir: copy to DB overwriting if changed
                # (annot-dir version may have annotations)
                annotpath = annotfiles[afnode['uid']]['annot-path']
                if hashFile(afpath) != hashFile(annotpath):
                    shutil.copyfile(annotpath, afpath)
                    addFileStats(afnode, afpath)
                    afnode.save()
                    logging.info("Importing: %s", annotpath.name )
                else:
                    logging.info("Unchanged: %s", annotpath.name)

            # File dealt with (Exported/Imported/Unchanged)
            annotfiles[afnode['uid']] = {'sync':True}

    for annotuid,annotdata in annotfiles.items():
        if 'sync' not in annotdata:
            # Not in DB but in  annot-dir: delete annot-dir file (it's been removed from annotation group)
            logging.info(" Deleting: %s", annotdata['annot-path'].name)
            annotdata['annot-path'].unlink()
            # TODO check to see if there are changes and warn? --force keyword?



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
    parser_add.add_argument('-g', nargs='?', action='append', default=[], help='Add group (repeat to add several groups)')

    parser_attach = sub.add_parser('attach', help='Attach suplementary file to Ook database Document')
    parser_attach.add_argument('dbpath', nargs='?', help='path to ook database',type=Path)
    parser_attach.add_argument('itemid', nargs='?', help='Document uid')
    parser_attach.add_argument('filepath', nargs='?', help='file to attach', type=Path)

    parser_annotate = sub.add_parser('annotate', help='Sync files to annotate')
    parser_annotate.add_argument('dbpath', nargs='?', help='path to ook database', type=Path)

    args=parser.parse_args()
    # print(args)


    if args.cmd=='createdb':
        createdb(args.dbpath)
    elif args.cmd == 'info':
        info(args.dbpath)
    elif args.cmd == 'add':
        add(args.dbpath, args.filepaths, args.g)
    elif args.cmd == 'annotate':
        sync_annotate(args.dbpath)
    elif args.cmd == 'attach':
        attach(args.dbpath, args.itemid,args.filepath)
