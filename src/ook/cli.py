#!/usr/bin/env python3
import os, sys, shutil, time
from pathlib import Path
import argparse, pprint
from .core.ook import OokGraph, addDocumentNodeFromFile, \
    addFile, addFileStats, hashFile, linkOrCreatePeople, linkOrCreateSource, \
    linkOrCreateGroups, stripNonAlnum, makeCitekey, fileInspection, copyUserKeys, \
    matchPerson, matchSource, updatePostEdit, humanSize, atomicCopy
from .eeks import collectEeks
from .storage.graphydb import NSet, ESet
from .core import auth
from .core.exceptions import BaseAppException
from .core.sessions import load_sessions
from .config import settings
import getpass

import logging

ANNOTATEBASEPATH = settings.annotate_base.expanduser()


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
    (path/"INBOX").mkdir()
    (path/"ANNOTATE").mkdir()
    (path/"TRASH").mkdir()
    dbpath = Path(path)/"graph.db"
    G = OokGraph(dbpath.as_posix())

    # Add user
    name=input("Name: ")
    email=input("Email: ")
    auth.add_user(G, email, name, ask_new_password())


#
# User administration
#
def open_library(path):
    '''
    Open an existing library (OokGraph would silently create a new one)
    '''
    gpath = Path(path).expanduser()/"graph.db"
    if not gpath.exists():
        raise SystemExit(f"No Ook library at {path}")
    return OokGraph(gpath.as_posix())

def ask_new_password():
    '''
    Prompt for a new password twice
    '''
    while True:
        passwd = getpass.getpass("New password: ")
        if not passwd:
            print("Password must not be empty")
        elif passwd != getpass.getpass("Repeat password: "):
            print("Passwords don't match")
        else:
            return passwd

def listusers(path):
    G = open_library(path)
    sessions = load_sessions(G)
    now = time.time()
    users = auth.list_users(G)
    print(f"{'Email':35} {'Name':25} {'Sessions':>8}  Disabled")
    for user in users:
        n = sum(1 for s in sessions.values() if s['user'] == user['email'] and s['expires'] > now)
        print(f"{user['email']:35} {user.get('name',''):25} {n:>8}  {'yes' if user.get('disabled') else ''}")
    print(f"{len(users)} user(s)")

def adduser(path, email=None):
    G = open_library(path)
    if email is None:
        email = input("Email: ")
    # check before prompting (add_user checks again)
    if G.getUser(email.strip()) is not None:
        raise SystemExit(f"User '{email.strip()}' already exists")
    name = input("Name: ")
    auth.add_user(G, email, name, ask_new_password())
    print(f"Added user '{email.strip()}'")

def setpassword(path, email):
    G = open_library(path)
    if G.getUser(email) is None:
        raise SystemExit(f"No user '{email}'")
    ended = auth.set_password(G, email, ask_new_password())
    print(f"Password changed for '{email}', {ended} session(s) logged out")

def deleteuser(path, email, yes=False):
    G = open_library(path)
    if G.getUser(email) is None:
        raise SystemExit(f"No user '{email}'")
    if not yes and input(f"Delete user '{email}'? [y/N] ").strip().lower() != 'y':
        print("Cancelled")
        return
    result = auth.delete_user(G, email)
    print(f"Deleted user '{email}', {result['sessions']} session(s) logged out")
    if result['spaces']:
        print(f"{result['spaces']} space(s) belonging to the user were kept but are no longer linked to a user")

def disableuser(path, email):
    G = open_library(path)
    ended = auth.set_disabled(G, email, True)
    print(f"Disabled user '{email}', {ended} session(s) logged out")

def enableuser(path, email):
    G = open_library(path)
    auth.set_disabled(G, email, False)
    print(f"Enabled user '{email}'")


def backup(path, destination=None, overwrite=False, check=True):
    '''
    Back up the library database (graph.db), safe while the web app is running.
    destination: a file, or a directory for a timestamped file; default <library>/Backups/
    '''
    G = open_library(path)
    name = f"graph-{time.strftime('%Y%m%d-%H%M%S')}.db"
    if destination is None:
        destination = Path(path).expanduser()/"Backups"/name
    elif destination.is_dir() or str(destination).endswith(os.sep):
        destination = destination/name
    try:
        result = G.backup(destination, overwrite=overwrite, check=check)
    except FileExistsError as x:
        raise SystemExit(f"{x} (use --overwrite to replace it)")
    finally:
        G.close()
    checked = f", quick_check {result['check']}" if check else ""
    print(f"Backed up to {result['path']} ({humanSize(result['bytes'])}{checked})")
    print(f"Note: only the database; back up {Path(path).expanduser()/'Files'} separately")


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
        updatePostEdit(dnode)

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
    path points to the database
    '''

    gpath = path/"graph.db"

    if not gpath.exists():
        raise Exception('db does not exit')

    g = OokGraph(gpath.as_posix())

    # make sure annotation dir for DB exists
    ANNOTATEPATH = ANNOTATEBASEPATH/path.stem
    if not ANNOTATEPATH.exists():
        ANNOTATEPATH.mkdir(parents=True)

    # find all pdf files to depth 1
    # filename must have the uid at the end (space separated)
    annotfiles = {}
    for af in ANNOTATEPATH.glob('*/*.pdf'):
        uid = af.stem.split()[-1]
        if uid in annotfiles:
            logging.error(f'UID {uid} appears multiple times in {ANNOTATEPATH}')
        annotfiles[uid] = {'annot-path': af}

    # grab list of nodes marked for annotation
    nodes = g.fetch('(n:Document)', WHERE='n.data.annotate IS NOT NULL')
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
                updatePostEdit(fnode)

            afpath = g.filepath(afnode)

            if afnode['uid'] not in annotfiles:
                # In DB but not in annot-dir: copy to annot-dir
                title = node.get('title','Unknown Title').title()
                title = ''.join([x for x in title if (x.isalnum() or x==' ')])
                year = node.get('date', ["0000"])[0]
                citekey = node.get('citekey', makeCitekey(node))
                name = "{} {} {}{}".format(year, title, afnode['uid'], afpath.suffix)

                folder = node['annotate'].strip()
                if len(folder) == 0:
                    folder = 'default'
                (ANNOTATEPATH/folder).mkdir(exist_ok=True)
                shutil.copyfile(afpath, ANNOTATEPATH/folder/name)
                logging.info("Exporting: %s/%s", folder,name)
                # TODO if folder changes then move it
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
                    pass
                    #logging.info("Unchanged: %s", annotpath.name)

                # if subdir empty then remove it
            updatePostEdit(node)
            # File dealt with (Exported/Imported/Unchanged)
            annotfiles[afnode['uid']] = {'sync':True}

    for annotuid,annotdata in annotfiles.items():
        if 'sync' not in annotdata:
            # Not in DB but in  annot-dir: delete annot-dir file (it's been removed from annotation group)
            logging.info(" Deleting: %s", annotdata['annot-path'].name)
            annotdata['annot-path'].unlink()
            try:
                Path(annotdata['annot-path']).parent.rmdir()
            except:
                pass
            # TODO check to see if there are changes and warn? --force keyword?


def watch(path):
    '''
    Watch directory for files, import them when they arrive
    '''
    pass


def merge(path1, path2):
    '''
    Merge two databases
    '''
    gpath1 = path1/"graph.db"
    gpath2 = path2/"graph.db"

    if not gpath1.exists():
        raise Exception('db1 does not exit')
    if not gpath2.exists():
        raise Exception('db2 does not exit')

    g1 = OokGraph(gpath1.as_posix())
    g2 = OokGraph(gpath2.as_posix())

    mergeNewer(g1,g2)

class Result:
    '''
    Result of matching attempts on nodes and edges
    One of:
    - status=new
    - status=match, node=<matched node>
    - status=match, edge=<matched edge>
    - status=error, error="error message"
    '''
    def __init__(self, status, node=None, edge=None, error=""):
        self.status = status # one of 'new', 'match', or 'error'
        self.node = node
        self.edge = edge
        self.error = error

    
def matchNode(g, n):
    '''
    Find node equivalent to n in g
    '''

    # Assume it's new, override later
    result = Result('new')

    if n['kind'] == 'Group':
        nodes = g.fetch('(n:Group)', WHERE='n.data.name = :name', name=n['name'])
        if len(nodes) == 1:
            result = Result('match', node=nodes[0])
        elif len(nodes) > 1:
            result = Result('error', error='{}:{} "{}" matches multiple group names: [{}]'.format(n['uid'],n['kind'],n['name'],','.join([f['uid'] for f in nodes])))

    elif n['kind'] == 'Source':
        # Use ook.matchSource as this is what automatic matching uses
        node = matchSource(g, n.data)
        if node is not None:
            result = Result('match', node=node)

    elif n['kind'] == 'File':
        nodes = g.fetch('(n:File)', WHERE='n.data.blake2b = :blake', blake=n['blake2b'])
        # TODO annotated files with duplicate hash?
        if len(nodes) == 1:
            result = Result('match', node=nodes[0])
        elif len(nodes) > 1:
            result = Result('error', error='{}:{} matches multiple files: [{}]'.format(n['uid'],n['kind'],','.join([f['uid'] for f in nodes])))

    elif n['kind'] == 'Person':
        # Use ook.matchPerson as this is what automatic matching does anyway
        # This will do partial matches too
        node = matchPerson(g, n.data)
        if node is not None:
            result = Result('match', node=node)

    elif n['kind'] == 'Missing':
        # match Missing so we can account for all nodes in g2
        node = g.fetch('(n:Missing)', WHERE='n.data.citekey = :citekey', citekey=n['citekey']).one
        if node is not None:
            result = Result('match', node=node)

    elif n['kind'] == 'Document':

        if len(n.get('title',''))==0:
            result = Result('error',error="{}:{} doesn't have a title".format(n['uid'],n['kind']))
        elif len(n.get('type',''))==0:
            result = Result('error',error="{}:{} doesn't have a type".format(n['uid'],n['kind']))
        else:
            nodes = g.fetch('(n:Document)', WHERE='n.data.title = :title AND n.data.type = :ntype', title=n['title'], ntype=n['type'])

            citekey = makeCitekey(n)

            # TODO successively match on more and more data

            matched = NSet()
            for node in NSet(nodes):

                if citekey == makeCitekey(node):
                    matched.add(node)

            if len(matched) == 1:
                result = Result('match', node=matched[0])
            elif len(matched) > 1:
                result = Result('error', error='{}:{} matches multiple Document nodes: [{}]'.format(n['uid'],n['kind'],','.join([f['uid'] for f in matched])))

            # TODO if poor data on nodes will end up with lots of files attached to same node
            # TODO also match on citekey? (should be more stringent than citekey at least)

    else:
        result = Result('error', '{}:{} did not match a known kind'.format(n['uid'],n['kind']))

    return result

def matchEdge(g, startuid, enduid, e):
    '''
    Find edge equivalent to e in g between startuid and enduid
    '''

    edges = g.fetch('-[e]>', WHERE='e.startuid = :startuid AND e.enduid = :enduid AND e.kind = :kind',
                    startuid=startuid, enduid=enduid, kind=e['kind'])

    # As a first pass assume each edge type is uniques between nodes
    # TODO fix multiple edges of same kind
    if len(edges) == 0:
        return Result('new')
    elif len(edges) == 1:
        return Result('match', edge=edges[0])
    else:
        return Result('error', error="Multiple edges of kind '{}' found between {} and {}.".format(e['kind'], startuid, enduid))


def mergeNewer(g1,g2):
    '''
    Add nodes and edges from g2 into g1 if they don't exist, update n1 if n2 newwer
    This trusts g2
    '''

    # keep track of node equivalences so we can check edges
    # All the nodes in 2 end up in this dict (unless error)
    # pointing at existing or new unsaved nodes in g1
    node2to1 = {}
    skipped = set()

    # TODO handle importing files
    # TODO relink persons and source?
    # TODO skip problematic nodes and edges (so user has another go?), should be repeatable, more reliable this way

    newnodeuids = set()
    newnodes = NSet()
    updatenodes = NSet()
    unchangednodeuids = set()
    errors = []

    newedges = ESet()
    updateedges = ESet()
    unchangededgeuids = set()

    newfiles = []
    updatedfiles = []

    #
    # Collect new or updated nodes
    #
    for n2 in g2.fetch('(n)'):

        result = matchNode(g1, n2)

        if result.status == 'error':
            skipped.add(n2['uid'])
            errors.append(result.error)

        elif result.status == 'match':
            n1 = result.node
            node2to1[n2['uid']]=n1['uid']

            if n2['mtime'] > n1['mtime']:
                 # update keys and make sure dates match so can be safely repeated
                copyUserKeys(n2, n1, overwrite=True)
                n1['ctime'] = n2['ctime']
                n1['mtime'] = n2['mtime']
                updatenodes.add(n1)
            else:
                unchangednodeuids.add(n2['uid'])

        elif result.status == 'new':
            # create new node (with new uid) and copy across data
            # keep record of uid correspondence for matching edges
            n1 = g1.Node(n2['kind'])
            node2to1[n2['uid']]=n1['uid']
            newnodeuids.add(n2['uid'])

            # update keys and make sure dates match so can be safely repeated
            copyUserKeys(n2, n1, overwrite=True)
            n1['ctime'] = n2['ctime']
            n1['mtime'] = n2['mtime']
            if n1['kind'] == 'File':
                # if it's a File, store the path so we can copy binaries across
                n1['_source'] = g2.filepath(n2)

            newnodes.add(n1)

    #
    # Collect new or updated edges
    #
    for e2 in g2.fetch('-(e)>'):
        startuid = e2['startuid']
        enduid = e2['enduid']

        if startuid in skipped or enduid in skipped:
            # one of the endpoints had an error
            errors.append('Edge {}:{} skipped as one of its nodes was skipped'.format(e2['uid'],e2['kind']))
            continue
        elif startuid in newnodeuids or enduid in newnodeuids:
            # N.B. new, updated, and unchanged nodes in 2 end up in node2to1
            e2 = g1.Edge(node2to1[startuid], e2['kind'], node2to1[enduid])
            newedges.add(e2)
            continue

        result = matchEdge(g1, node2to1[startuid], node2to1[enduid], e2)

        if result.status == 'error':
            errors.append(result.error)

        elif result.status == 'new':
            e1 = g1.Edge(node2to1[startuid], e2['kind'], node2to1[enduid])
            # update keys and make sure dates match so can be safely repeated
            copyUserKeys(e2, e1, overwrite=True)
            e1['ctime'] = e2['ctime']
            e1['mtime'] = e2['mtime']
            newedges.add(e1)
        else:
            e1 = result.edge
            if e2['mtime'] > e1['mtime']:
                # update keys and make sure dates match so can be safely repeated
                copyUserKeys(e2, e1, overwrite=True)
                e1['ctime'] = e2['ctime']
                e1['mtime'] = e2['mtime']
                updateedges.add(e1)

    #
    # Collect new or updated files
    #
    for n in newnodes:
        if n['kind'] == 'File':
            target = g1.filepath(n)
            if target.exists():
                errors.append("File '{}' already exists! (uid clash?)".format(target.as_posix()))
            else:
                newfiles.append({'source':n['_source'], 'target':target})
    for n in updatenodes:
        if n['kind'] == 'File':
            target = g1.filepath(n)

            if target.exists():
                errors.append("File '{}' already exists! (uid clash?)".format(target.as_posix()))
            else:
                updatedfiles.append({'source':n['_source'], 'target':target})


    logging.info("NODE Summary: New: {}, updated: {}, unchanged: {}".format(len(newnodes),len(updatenodes),len(unchangednodeuids)))
    logging.info("EDGE Summary: New: {}, updated: {}, unchanged: {}".format(len(newedges),len(updateedges),len(unchangededgeuids)))
    logging.info("FILE Summary: New: {}, updated: {}".format(len(newfiles),len(updatedfiles)))

    if len(errors)>0:
        for err in errors:
            logging.fatal(err)

        logging.fatal('All errors need to be fixed before merging')
        return

    response = input("Continue? [y/n]:")
    if response != 'y':
        return
    #
    # Good to go
    #
    logging.info("Saving new or updated nodes")
    newnodes.save()
    updatenodes.save()
    newedges.save()
    updateedges.save()

    # file handling
    logging.info("Copying files")
    for f in newfiles+updatedfiles:
        source = f['source']
        target = f['target']
        targetdir = target.parent

        if not targetdir.exists():
            targetdir.mkdir(parents=True)

        # an interrupted merge leaves each file either old or new, never truncated
        atomicCopy(source, target)

    # finally, update temp variables and fts
    logging.info("Updating cached variables and FTS")
    for n in newnodes|updatenodes:
        updatePostEdit(n)


#
# Command line interface
#
# (name, summary) by group: used for the grouped command list and each command's help
COMMANDS = [
    ("Library", [
        ("createdb", "Create an empty library and its first user"),
        ("info", "Print statistics about a library"),
        ("backup", "Back up the library database (safe while the app runs)"),
        ("add", "Import files as new documents"),
        ("attach", "Attach a supplementary file to an existing document"),
        ("annotate", "Sync files in the annotation folder with the library"),
        ("merge", "Merge a second library into the first (newer items win)"),
        ("watch", "Watch a directory and import new files (not implemented)"),
    ]),
    ("Users", [
        ("listusers", "List users, their active sessions and whether they are disabled"),
        ("adduser", "Add a user (prompts for name and password)"),
        ("setpassword", "Set a user's password and log out their sessions"),
        ("disableuser", "Stop a user logging in and log out their sessions"),
        ("enableuser", "Allow a disabled user to log in again"),
        ("deleteuser", "Delete a user and log out their sessions"),
    ]),
    ("Other", [
        ("help", "Show help for ook or for a command"),
    ]),
]

EPILOG = """\
examples:
  ook createdb ~/papers.ook
  ook adduser ~/papers.ook alice@example.com
  ook add ~/papers.ook paper.pdf -g Physics -g Reading
  ook backup ~/papers.ook
  ook help adduser

Library paths are .ook directories. Settings (e.g. the annotation folder)
come from OOK_* environment variables or a .env file in the current directory;
see .env.example. Start the web app with ook-web."""

def build_parser():
    summaries = {name: summary for _, cmds in COMMANDS for name, summary in cmds}
    width = max(len(name) for name in summaries)
    listing = "\n\n".join(
        f"{group}:\n" + "\n".join(f"  {name:{width}}  {summary}" for name, summary in cmds)
        for group, cmds in COMMANDS)

    parser = argparse.ArgumentParser(
        prog="ook",
        usage="ook [-h] <command> [<args>]",
        description=f"Ook reference manager: library and user administration.\n\n{listing}",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    # the grouped listing above replaces argparse's own command list
    sub = parser.add_subparsers(dest="cmd", metavar="<command>", help=argparse.SUPPRESS, prog="ook")

    def command(name):
        return sub.add_parser(name, help=summaries[name], description=summaries[name])

    def library_arg(p, help='path to the ook library (.ook directory)'):
        p.add_argument('dbpath', metavar='library', help=help, type=Path)

    # Library
    p = command('createdb')
    library_arg(p, 'path for the new library, must end in .ook and not exist')

    p = command('info')
    library_arg(p)

    p = command('backup')
    library_arg(p)
    p.add_argument('destination', nargs='?', type=Path,
                   help='backup file, or directory for a timestamped file (default: <library>/Backups/)')
    p.add_argument('--overwrite', action='store_true', help='replace an existing backup file')
    p.add_argument('--no-check', dest='check', action='store_false', help="don't run SQLite's quick_check on the backup")

    p = command('add')
    library_arg(p)
    p.add_argument('filepaths', metavar='file', nargs='+', help='files to import', type=Path)
    p.add_argument('-g', metavar='group', action='append', default=[], help='add documents to group (repeat for several groups)')

    p = command('attach')
    library_arg(p)
    p.add_argument('itemid', metavar='uid', help='uid of the document')
    p.add_argument('filepath', metavar='file', help='file to attach', type=Path)

    p = command('annotate')
    library_arg(p)

    p = command('merge')
    p.add_argument('dbpath1', metavar='library', help='library to merge into', type=Path)
    p.add_argument('dbpath2', metavar='other', help='library to merge from (trusted)', type=Path)

    p = command('watch')
    p.add_argument('dirpath', metavar='directory', help='directory to watch', type=Path)

    # Users
    p = command('listusers')
    library_arg(p)

    p = command('adduser')
    library_arg(p)
    p.add_argument('email', nargs='?', help='email used to log in (prompted for if omitted)')

    for name in ['setpassword', 'disableuser', 'enableuser']:
        p = command(name)
        library_arg(p)
        p.add_argument('email', help='email of the user')

    p = command('deleteuser')
    library_arg(p)
    p.add_argument('email', help='email of the user')
    p.add_argument('-y', '--yes', action='store_true', help="don't ask for confirmation")

    # Other
    p = command('help')
    p.add_argument('topic', metavar='command', nargs='?', choices=list(sub.choices), help='command to show help for')

    return parser, sub

def main():
    logging.basicConfig(level=logging.DEBUG)

    parser, sub = build_parser()
    args = parser.parse_args()

    try:
        run_command(args, parser, sub)
    except BaseAppException as x:
        # Expected errors e.g. duplicate user: message only, no traceback
        raise SystemExit(f"Error: {x.message}")

def run_command(args, parser, sub):
    if args.cmd=='createdb':
        createdb(args.dbpath)
    elif args.cmd == 'info':
        info(args.dbpath)
    elif args.cmd == 'backup':
        backup(args.dbpath, args.destination, args.overwrite, args.check)
    elif args.cmd == 'add':
        add(args.dbpath, args.filepaths, args.g)
    elif args.cmd == 'annotate':
        sync_annotate(args.dbpath)
    elif args.cmd == 'attach':
        attach(args.dbpath, args.itemid,args.filepath)
    elif args.cmd == 'watch':
        watch(args.dirpath)
    elif args.cmd == 'merge':
        merge(args.dbpath1, args.dbpath2)
    elif args.cmd == 'listusers':
        listusers(args.dbpath)
    elif args.cmd == 'adduser':
        adduser(args.dbpath, args.email)
    elif args.cmd == 'setpassword':
        setpassword(args.dbpath, args.email)
    elif args.cmd == 'disableuser':
        disableuser(args.dbpath, args.email)
    elif args.cmd == 'enableuser':
        enableuser(args.dbpath, args.email)
    elif args.cmd == 'deleteuser':
        deleteuser(args.dbpath, args.email, args.yes)
    elif args.cmd == 'help' and args.topic is not None:
        sub.choices[args.topic].print_help()
    else:
        # 'help' or no command
        parser.print_help()


if __name__ == "__main__":
    main()
