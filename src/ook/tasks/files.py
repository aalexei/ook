from ..core import ook, bibtex
import logging
import shutil, time
from collections import Counter
from pathlib import Path

#
# Annotation
#

def getAnnotationDir(G, dnode):
    '''
    Get (and possily create) the directory where the annotation file will go.
    '''
    if 'annotate' not in dnode:
        raise Exception(f"Node {dnode['uid']} not marked for annotate")

    # TODO should sanitise annotate more stripNonAlum? Need to do this in UI too
    # XXX
    annotate_dir = G.annotatepath/dnode['annotate'].strip()

    # ensure path exists before returning it
    if not annotate_dir.exists():
        annotate_dir.mkdir(parents=True)

    return annotate_dir

def pushAnnotated(dnode):
    '''
    Push out document files for annotation
    If already annotated push out annotated file
    '''
    if 'annotate' not in dnode:
        logging.info("Node %s doesn't have 'annotate', not pushing out for annotation.", dnode['uid'])
        return

    G = dnode.graph
    adir = getAnnotationDir(G, dnode)

    title = dnode.get('title','Unknown Title').title()
    title = ''.join([x for x in title if (x.isalnum() or x==' ')])
    year = dnode.get('date', ["0000"])[0]

    for fnode in dnode.outN('n.kind = "File"', ORDER='e.data.order'):
        anode = fnode.outN('e.kind = "Annotated"').one
        if anode is None:
            # create a copy of the file to be annotated
            # and set anode to that copy node
            logging.debug("Creating a copy of the file to annotate")
            fpath = G.filepath(fnode)
            # copy filenode under new uid
            out = ook.addFile(G, fpath, allow_duplicates=True)
            if out['status'] == 'error':
                logging.warning("Unable to add annotation copy, error %s", out['error'])
                continue

            anode = out['node']
            G.Edge(fnode,'Annotated',anode).save()
            ook.updatePostEdit(fnode)

        name = "{} {} {}{}".format(year, title, anode['uid'], anode['ext'])
        apath = G.filepath(anode)
        shutil.copyfile(apath, adir/name)

        logging.info("Exporting: %s/%s", adir,name)

def pullAnnotated(dnode, remove=True):
    '''
    Pull in any annotated versions from annotation dir.
    If remove=True remove annotated file from dir
    and if there is no change in annotated version remove from DB
    '''
    G = dnode.graph
    # collect the annotated nodes in graph for this Document
    annotatednodes = {}
    for fnode in dnode.outN('n.kind = "File"'):
        for anode in fnode.outN('e.kind = "Annotated"'):
            annotatednodes[anode['uid']] = anode

    annotatepath = G.annotatepath
    for apath in annotatepath.glob('*/*.pdf'):
        uid = apath.stem.split()[-1]
        if uid in annotatednodes:
            fpath = G.filepath(annotatednodes[uid])
            fstat = fpath.stat()
            astat = apath.stat()
            if (ook.hashFile(fpath) != ook.hashFile(apath)) and (astat.st_mtime > fstat.st_mtime):
                # The annotated file has more recent changes than the one in DB
                logging.info("Importing: %s", apath.name)

                shutil.copyfile(apath, fpath)
                ook.addFileStats(fnode, fpath)
                fnode.save()
            # remove annotated file
            if remove:
                apath.unlink()

                # try and remove directory, will only work if empty
                try:
                    apath.parent.rmdir()
                except:
                    pass
    # If there is no change in annotation remove it (if remove==True)
    # TODO implement ... (or is it more efficient to do it periodically?)
    # May break node deletion code if node is removed here

def syncAnnotations(G):
    '''
    Scan annotations dir and import or export changed files.
    '''

    annotatepath = G.annotatepath

    # find all pdf files to depth 1
    # filename must have the uid at the end (space separated)
    annotfiles = {}
    for apath in annotatepath.glob('*/*.pdf'):
        uid = apath.stem.split()[-1]

        # get grap node
        fnode = G.getuid(uid)

        if fnode is None:
            logging.error(f"uid of annotated file {apath} not in DB! (skipping)")
            continue

        fpath = G.filepath(fnode)

        if ook.hashFile(fpath) != ook.hashFile(apath):

            fstat = fpath.stat()
            astat = apath.stat()
            if fstat.st_mtime > astat.st_mtime:
                # copy from DB to annotate dir
                logging.info("Exporting: %s", apath.name)
                shutil.copyfile(fpath, apath)

            else:
                # copy from annotate dir to DB
                logging.info("Importing: %s", apath.name)

                shutil.copyfile(apath, fpath)
                ook.addFileStats(fnode, fpath)
                fnode.save()


def scanInbox(G):
    '''
    Scan INBOX for files and import if found, then move to Trash.
    '''

    inboxpath = G.inboxpath

    for fpath in inboxpath.glob('*'):
        # for the moment only import specific file types
        if fpath.suffix.lower() in ['.pdf','.djvu','.djv']:
            result = ook.addDocumentNodeFromFile(G, fpath)

            if result['status'] != 'error':
                dnode = result['document']
            else:
                logging.warning('Error occured, skipping %s (%s)',fpath, result['error'] )
                continue

            try:
                ook.linkOrCreatePeople(dnode)
            except Exception as x:
                logging.warning('Error occured while linking people', x)

            try:
                ook.linkOrCreateSource(dnode)
            except Exception as x:
                logging.warning('Error occured while linking source', x)

            # ook.linkOrCreateGroups(dnode, groups)
            ook.updatePostEdit(dnode)

            moveToTrash(G, fpath)


def generate_bibfile(G, bibpath):
    '''
    Generate bibfile from Ook graph
    Keep only valid citekeys and ensure they are unique
    bibpath.parent must exist and be a dir
    '''
    # For reporting stats on logging
    c = Counter()

    bibpath = Path(bibpath).expanduser()
    if not bibpath.parent.is_dir():
        logging.error('Bibfile generation failed: %s is not a directory', bibpath.parent)
        return

    if bibpath.exists():
        bibmod = bibpath.stat().st_mtime
        gmod = G.lastnodechange(kind="Document")
        if gmod-bibmod <= 0:
            # No relevant changes, don't update bib file
            return

    docs = G.fetch('(n:Document)')
    # Collect docs indexed by citekey
    ck_docs = {}
    for d in docs:
        if 'citekey' not in d:
            logging.warning('No citekey for %s', d['uid'])
            continue
        else:
            ck = d['citekey']
        if '_' in ck:
            # Skip over docs with ill formed keys
            c[0] += 1
            continue
        else:
            if ck not in ck_docs:
                ck_docs[ck] = [d]
            else:
                ck_docs[ck].append(d)


    suffix = "abcdefghijklmnopqrstuvwxyz"
    docs2 = []
    for ck,ds in ck_docs.items():
        if len(ds)>1:
            ds.sort(key=lambda x: x['ctime'])
            c[len(ds)]+=1
            for i,d in enumerate(ds):
                d['citekey'] += suffix[i]
                docs2.append(d)
        else:
            docs2.append(ds[0])

    bib = "@COMMENT{Automatically generated by Ook. May get overriden.}\n\n"+bibtex.toBibTex(docs2)
    # LaTeX may read the file at any time: never leave it half written
    ook.atomicWrite(bibpath, bib)

    logging.info(f'Generated {bibpath}: tot docs: {len(docs)}, invalid/duplicate citekeys: {c}, generated {len(docs2)} entries.')


def moveToTrash(G, path):
    '''
    Move file to trash
    '''

    # TODO check other platforms handling of trash

    trashpath = G.trashpath

    for i in range(100):
        name = f"{path.stem}_{time.time_ns()}{path.suffix}"
        tpath = trashpath/name
        if not tpath.exists():
            break
    else:
        raise Exception(f'Unable to move {path} to trash!')

    shutil.move(path.as_posix(), tpath.as_posix())
