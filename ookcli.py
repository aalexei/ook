#!/usr/bin/env python3
import os, sys, shutil
from pathlib import Path
import argparse, pprint
from ook_core.ook import OokGraph, addDocumentNodeFromFile, matchPerson, matchSource, addFile, addFileStats, hashFile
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



def strip_nonalnum(text):
    return ''.join(x for x in text if x.isalnum())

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
                num = strip_nonalnum(node[k])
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
                    logging.warn("Unable to add annotation copy, error %s", out['error'])
                    continue

                afnode = out['node']
                g.Edge(fnode,'Annotated',afnode).save()

            afpath = g.filepath(afnode)

            if afnode['uid'] not in annotfiles:
                # In DB but not in annot-dir: copy to annot-dir
                # Filname: <citekey>_<CamelCaseTitle>_<uid><suffix>
                title = strip_nonalnum( node.get('title','Unknown Title').title() )
                name = "{}_{}_{}{}".format(autocitekey(node), title, afnode['uid'], afpath.suffix)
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
