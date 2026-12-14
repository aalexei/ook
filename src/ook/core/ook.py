from pathlib import Path
import unicodedata
import sys, os, configparser, subprocess, shutil
import importlib.util
import re, ast, inspect, mimetypes
import hashlib, base64
from . import parsing
from .exceptions import BaseAppException, ValidationException
from ..storage import graphydb
from .. import eeks as eek
from ..tasks import files
from pprint import pprint

import logging

#
# General
#

# add some path methods
class OokGraph(graphydb.Graph):


    FTSnodefields=['ty','ti','ab','gr','re','na','ci','fa','ki','an','mi','ra']
    FTSedgefields=None

    # Lookups by citekey, file hash and login
    INDEXES = graphydb.Graph.INDEXES + [
        "CREATE INDEX IF NOT EXISTS nodes_citekey ON nodes(json_extract(data, '$.citekey'))",
        "CREATE INDEX IF NOT EXISTS nodes_blake2b ON nodes(json_extract(data, '$.blake2b'))",
        "CREATE INDEX IF NOT EXISTS nodes_email ON nodes(json_extract(data, '$.email'))",
    ]

    def __init__(self, path=':memory:'):

        if path==':memory:':
            raise Exception('graph cannot be in memory only!')

        if path.endswith('.ook'):
            path+='/graph.db'
        path = Path(path).expanduser().as_posix()
        super().__init__(path)

        if sys.platform in ['darwin']:
            self.ookdir = Path("~/Library/Application Support/Ook").expanduser()
        else:
            self.ookdir = Path("~/.ook").expanduser()

        self.eekdir = Path(self.ookdir/"Eeks")

        # Built-in eeks shipped with the package
        self.ookeekdir = Path(eek.__file__).parent

        self.dbdirpath = Path(path).parent.resolve()

        # TODO Check to see if FTS exists and only reset if changed or missing
        #self.resetfts(nodefields=self.FTSnodefields, edgefields=self.FTSedgefields)

    def initialiseApp(self):
        '''
        Initialise the structures to hold ook application preferences and caches
        '''

        if not self.ookdir.exists():
            self.ookdir.mkdir(parents=True)
        if not self.eekdir.exists():
            self.eekdir.mkdir(parents=True)

    def filepath(self, filenode):
        uid = filenode['uid']
        filename = '{}{}'.format(uid, filenode['ext'])
        return self.dbdirpath/"Files"/uid[:2]/uid/filename

    def textpath(self, filenode):
        uid = filenode['uid']
        filename = "text.txt"
        return self.dbdirpath/"Files"/uid[:2]/uid/filename

    @property
    def dbpath(self):
        return self.dbdirpath/"graph.db"
    @property
    def filesdir(self):
        return self.dbdirpath/"Files"
    @property
    def dbname(self):
        return self.dbdirpath.stem
    @property
    def trashpath(self):
        return self.dbdirpath/"TRASH"
    @property
    def inboxpath(self):
        return self.dbdirpath/"INBOX"
    @property
    def failedpath(self):
        # files that couldn't be imported, with an .error.txt note each
        return self.dbdirpath/"FAILED"
    @property
    def annotatepath(self):
        return self.dbdirpath/"ANNOTATE"

    def getUser(self, username):
        '''
        Get user node matching username or None
        '''
        user = self.fetch('(n:User)', WHERE='n.data.email = :email',
                       email=username).one
        return user

# from https://stackoverflow.com/a/14996816
suffixes = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']
def humanSize(nbytes):
    i = 0
    while nbytes >= 1024 and i < len(suffixes)-1:
        nbytes /= 1024.
        i += 1
    f = ('%.1f' % nbytes).rstrip('0').rstrip('.')
    return '%s %s' % (f, suffixes[i])

def _atomic_target(target):
    '''
    Resolve symlinks so replacing the file keeps the link
    '''
    target = Path(target)
    return target.resolve() if target.is_symlink() else target

def _replace_with(partial, target):
    '''
    Flush partial to disk and rename it over target
    '''
    with open(partial, 'rb+') as f:
        os.fsync(f.fileno())
    os.replace(partial, target)

def atomicWrite(target, data):
    '''
    Write bytes or text to target without ever leaving a partly written file: write a
    temporary file in the same directory, then rename it over target. If anything fails
    the original target is untouched.
    '''
    target = _atomic_target(target)
    partial = target.with_name(f'.{target.name}.partial')
    try:
        if isinstance(data, str):
            partial.write_text(data)
        else:
            partial.write_bytes(data)
        _replace_with(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise

def atomicCopy(source, target):
    '''
    Copy source to target without ever leaving a partly copied file (see atomicWrite)
    '''
    target = _atomic_target(target)
    partial = target.with_name(f'.{target.name}.partial')
    try:
        shutil.copyfile(source, partial)
        _replace_with(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise

def hashFile(path, blocksize=1024 * 512):
    '''
    Compute BLAKE2b hash of file
    '''
    # Block size directly depends on the block size of your filesystem
    # to avoid performances issues
    filehash = hashlib.blake2b(digest_size=20)
    path = Path(path)
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(blocksize), b''):
            filehash.update(chunk)

    # compress by encoding in more characters
    # final .decode() converts to ascii from bytes
    comp = base64.b32encode(filehash.digest()).decode()

    return comp


def stripNonAlnum(text):
    '''
    strip out all non-ascii or numeric characters
    '''
    return ''.join(x for x in text if x.isalnum())


def makeCitekey(node):
    '''
    Generate a 10-character citekey
    '''

    if 'citekeymanual' in node:
        return node['citekeymanual']

    year = node.get('date', [0])[0]
    if year == 0:
        year = '____'

    author=''
    try:
        if 'author' in node:
            author = stripNonAlnum(stripAccents(node.get('author', [{'family':''}])[0]['family'].lower()))
        elif 'editor' in node:
            author = stripNonAlnum(stripAccents(node.get('editor', [{'family':''}])[0]['family'].lower()))
    except:
        pass
    if author == '':
        author = '___'
    else:
        author = author[:3]

    # something that can be determined from a princed reference to make key pseudo-unique
    num = ''
    for k in ['preprintid', 'articleid', 'startpage']:
        # Some preprints have ended up with an articleid too
        if k in node:
            num = stripNonAlnum(node[k])
            break
    else:
         # go for title if we don't have id (eg book)
         num=''.join([l[0].upper() for l in node.get('title','').split() if l[0].isalnum()])
    if num == '':
        num = '___'
    else:
        num = num[-3:]

    citekey = "{}{}{}".format(year, author, num)

    return citekey


def formatReference(doc):

    year = doc.get('date',[None])[0]

    if doc['type']=='preprint':
        pid = doc.get('preprintid','P???')
        pclass = doc.get('preprintclass','P???')
        plain = formatted = "[{}] {} ({})".format(pclass, pid, year)

    elif doc['type']=='article':
        if 'articleid' in doc:
            page = doc['articleid']
        else:
            page = doc.get('startpage','A???')
        volume = doc.get('volume','A???')
        plain = "{}, {} ({})".format(volume, page, year)
        formatted = "<b>{}</b>, {} ({})".format(volume, page, year)

    elif doc['type']=='book':
        plain = formatted = '({})'.format(year)

    elif doc['type']=='unpublished':
        plain = formatted = 'unpublished ({})'.format(year)

    elif doc['type']=='thesis':
        plain = formatted = 'thesis {} ({})'.format(doc.get('degree',''), year)

    else:
        plain = formatted = "unknown ({})".format(year)


    source = doc.outN('n.kind=="Source"').one
    if source is None:
        suid = '???'
        journal = '???'
    else:
        suid = source['uid']
        if 'abbreviation' in source:
            journal = source['abbreviation']
        else:
            journal = source['name']

    plain = '{} {}'.format(journal, plain)

    ref = {'ref': formatted, 'name':journal, 'uid':suid, 'plain':plain}

    return ref


def formatCrossrefRef(ref):
    '''
    format a reference returned by crossref reference list
    '''
    formats = {
        'key':'[<var>{}</var>]',
        'doi':' <a href="https://doi.org/{}">DOI</a>',
        'author':', {}',
        'article-title':', <i>{}</i>',
        'journal-title':', {}',
        'volume-title': ', {}',
        'volume':' <b>{}</b>',
        'first-page':', {}',
        'year':' ({})',
    }
    out = ''
    for k,f in formats.items():
        if k in ref:
            out += f.format(ref[k])
    others = []
    for k,v in ref.items():
        if k not in formats and k[0]!= '_':
            others.append( '{}:{}'.format(k,v) )
    if len(others)>0:
        out += ' <code>{{{}}}</code>'.format(', '.join(others))
    return out

def monthNumber(month):
    months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']
    return months.index(month[:3].lower()) + 1

def getAuthorList(n):
    '''
    Given a Document node, fetch the author list from linked Person nodes
    '''
    author_list = []
    authors = n.outN('e.kind=="Author"', ORDER='e.data.order')
    for author in authors:
        family =  author.get('family','')
        given = author.get('given',[])
        author_summary = {
            'family': family,
            'given': given,
            'full': ' '.join(given)+' '+family,
            'count': author.inE('e.kind="Author"', COUNT=True),
            'uid': author['uid'],
        }
        author_list.append(author_summary)
    return author_list

def getDocumentParent(node):
    '''
    Get a parent node which is a Document
    '''
    parent = None
    tmp = node
    for i in range(10):
        # if it's more than 10 deep something is wrong!
        parent = tmp.inN().one
        if parent is None or parent['kind']=='Document':
            break
        tmp=parent
    return parent

def linkOrCreatePeople(dnode):
    '''
    Either link or create Person nodes based on "author" or "editor" data
    '''

    g = dnode.graph
    for role in ['Author','Editor']:

        # remove edges and search again
        # This assumes there is no data stored in the edges beside author order
        # so can be deleted without loss of data
        # TODO reuse edges if possible - less impact on graph
        currentedges = dnode.outE('e.kind == "{}"'.format(role))
        for e in currentedges:
            e.delete()

        people = dnode.get(role.lower(),[])
        # Assumes: Author (kind) <-> author (key) and Editor (kind) <-> editor (key)
        for a,author in enumerate(people):
            # Search on family and given, link is match otherwise create new
            person = matchPerson(g, author)
            if person is None:
                person = g.Node('Person', **author).save()
                logging.debug('Created Person %s (%s)', person['uid'], person['family'])
            g.Edge(dnode, role, person, order=a).save()

def linkOrCreateSource(dnode):
    '''
    Either link or create Source nodes
    '''
    # Link in source (journal, publisher, institution)
    # base it on name field only
    # copy across other fields (e.g. location, short etc) if new
    g = dnode.graph

    # remove edges and search again
    # This assumes there is no data stored in the edges beside author order
    # so can be deleted without loss of data
    currentedges = dnode.outE('e.kind = "From"')
    for e in currentedges:
        e.delete()

    if 'source' in dnode:
        source = matchSource(g, dnode['source'])
        if source is None:
            source =  g.Node('Source', **dnode['source']).save()
            logging.debug('Created Source %s (%s)', source['uid'], source['name'])
        g.Edge(dnode, 'From', source).save()

def linkOrCreateGroups(dnode, groups):
    '''
    Either link or create Group nodes.
    groups = list of group names
    '''
    g = dnode.graph

    existing_groups = dnode.outN('n.kind = "Group"')
    existing_names = existing_groups.get('name')
    for name in groups:
        ngroup = g.fetch('(n:Group)', WHERE='n.data.name = :name', name=name).one
        if ngroup is None:
            ngrp =  g.Node('Group', name=name).save()
            g.Edge(dnode, 'In', ngrp).save()
            logging.debug('Created Group %s (%s)', ngrp['uid'], ngrp['name'])
        else:
            if ngroup['name'] not in existing_names:
                g.Edge(dnode, 'In', ngroup).save()
                logging.debug('Linked Group %s (%s)', ngroup['uid'], ngroup['name'])

def delinkGroups(dnode, groups):
    '''
    remove links to Group nodes
    groups = list of group names
    '''
    g = dnode.graph

    for e in dnode.outE('e.kind="In"'):
        n=e.end
        n_name = n.get('name',None)
        if n_name is not None and n_name in groups:
            e.delete()

def getAnnotatedMain(dnode):
    '''
    get node for annotated file if it exists
    '''
    Fs = dnode.outN('n.kind = "File"', ORDER='e.data.order').one
    af = None
    if Fs is not None:
        af = Fs.outN('e.kind = "Annotated"').one
    return af

def getAnnotatedOrMain(dnode):
    '''
    get main File node for Document, return annotated file if it exists
    '''
    Fs = dnode.outN('n.kind = "File"', ORDER='e.data.order').one
    if Fs is not None:
        af = Fs.outN('e.kind = "Annotated"').one
        if af is not None:
            Fs = af
    return Fs

def getAnnotatedOrSelf(fnode):
    '''
    get node for annotated file if it exists otherwise return fnode
    '''
    anode = fnode.outN('e.kind = "Annotated"').one
    if anode is not None:
        return anode
    else:
        return fnode

def getDocumentFromCitekey(G, citekey):
    '''
    Return document node from a citekey or None
    '''
    if citekey is None:
        return None

    dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)
    if len(dnodes)==0:
        logging.error(f'Citekey "{citekey}" failed to match any documents.')
        return None
    elif len(dnodes)>1:
        logging.error(f'Multiple documents matched citekey "{citekey}". Returning details for first match.')
        return dnodes.one
    else:
        return dnodes.one


def getDocumentFromNode(node):
    '''
    Return Document node from Document/File/Annotated File node or None
    '''

    G = node.graph

    if node is None:
        return None

    if node['kind']=='Document':
        # already a Document, just return it
        return node

    if node['kind']!='File':
        return None

    # first check to see if it's an annotated file
    parent=node.inN('e.kind="Annotated"').one
    if parent is not None and parent['kind']=='File':
        # step up one link in the chain
        node=parent

    parent=node.inN('e.kind="Attached"').one
    if parent is not None and parent['kind']=='Document':
        return parent

    return None


def getRecentDocuments(G, include_groups=True, limit=200):
    """
    Get a list of recently modified Documents.
    """

    nodes = G.fetch("(n:Document)", ORDER='n.data.mtime DESC', LIMIT=limit)
    edges = graphydb.ESet()

    if include_groups:
        group_edges = nodes.outE('e.kind = "In"')
        groups = group_edges.end
        nodes |= groups
        edges |= group_edges

    return nodes, edges


def matchGroup(graph, group):
    '''
    Find a matching Group node or return None
    '''
    match = graph.fetch('(n:Group)', WHERE='n.data.name = :name', name=group['name']).one
    return match

def matchSource(graph, source):
    '''
    Find a matching Source node to a source dict {type:str, name:str}
    '''

    # first try on full name
    match = graph.fetch('(n:Source)', WHERE='n.data.name = :name', name=source['name']).one
    if match is not None:
        return match

    # now try on abbreviation
    if 'abbreviation' in source:
        match = graph.fetch('(n:Source)', WHERE='n.data.abbreviation = :abbrev', abbrev=source['abbreviation']).one
        if match is not None:
            return match

    return None

def matchPerson(graph, name):
    '''
    Find a matching Person node to a name dict {given:[str], family:str, orcid:str}
    '''

    # First try matching on ORCID
    # Should also check name?
    if 'orcid' in name:
        orcmatch = graph.fetch('(n:Person)', WHERE='n.data.orcid = :orcid', orcid=name['orcid']).one

        if orcmatch is not None:
            return orcmatch

    # fetch all the people with same family names
    ps=graph.fetch('(n:Person)', WHERE='n.data.family = :family', family=name['family'])

    # now step through all authors till first exact match on given names
    for p in ps:
        if 'given' not in p and 'given' not in name:
            return p
        elif p.get('given','___X___') == name.get('given','___Y___'):
            # print('Exact match')
            return p

    # Nothing matched exactly now
    # match against reduced forms e.g. John Smith (on paper) -> J Smith (Person Node)
    for p in ps:
        if len(p['given'])!=len(name['given']):
            # Names differ in number of givens so assume not the same
            continue

        matched = True
        for given,target in zip(p['given'],name['given']):
            if given!=target and given[0]!=target:
                matched = False
        if matched:
            # print('Partial match')
            return p

    return None

def copyExistingKeys(keys, source, target):
    '''
    Copy keys from source to target if present in source
    '''
    for k in keys:
        if k in source:
            target[k] = source[k]


def copyUserKeys(source, target, overwrite=False):
    '''
    Copy keys from source to target skipping over structural keys. Can be used on Nodes and Edges
    '''
    for k in source.keys():
        if k not in ['kind','uid','ctime','mtime','startuid','enduid'] and not (overwrite and k in target):
            target[k] = source[k]

def copyNode(G, node):
    '''
    Create new node in G and copy all fields except uid
    Return without saving so adjustments can be made.
    '''
    target = G.Node(kind=node['kind'])
    for k in node.keys():
        if k not in ['kind','uid']:
            target[k] = node[k]
    return target


def fetchMeta(dnode, save=True):
    '''
    Fetch metadata for Document node
    '''

    # arxiv items may also wrongly have a doi for the published article
    iteminfo = {}
    if 'source' in dnode and dnode['source'].get('name','').lower()=='arxiv':
        copyExistingKeys(['preprintid','preprintclass','source'], dnode, iteminfo)
    else:
        copyExistingKeys(['doi','isbn'], dnode, iteminfo)

    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    result = eek.runEeks('Meta Discovery', iteminfo)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>

    if result['status'] == 'error':
        logging.debug(result['error'])
        return result

    data = result['data']

    # merge in the discovered data
    copyUserKeys(data, dnode)

    citekey = makeCitekey(dnode)
    dnode['citekey'] = citekey

    if save:
        dnode.save()

    return {'status':'ok'}


def copyMetaKeys(fnode, dnode):
    '''
    Copy across meta keys from file node to meta node
    '''
    if 'source' in fnode and fnode['source'].get('type','')=='archive':
        dnode['type'] = 'preprint'
        dnode['source'] = fnode['source']
        copyExistingKeys(['preprintid','preprintclass','preprintversion'], fnode, dnode)

    elif 'isbn' in fnode:
        dnode['type'] = 'book'
        copyExistingKeys(['isbn'], fnode, dnode)

    else:
        dnode['type'] = 'unknown'

    copyExistingKeys(['doi','issn'], fnode, dnode)
    dnode.save()

def reextractIdsFromFile(item):
    '''
    Extract text from document nodes main file and collect id keys like doi, isbn etc.
    Changes to File and Document nodes saved.
    '''
    # Eeeks should be registered before this
    fnode=item.outN('n.kind == "File"', ORDER='e.data.order').one
    result = {}
    if fnode is not None:
        # reextract text
        fpath = item.graph.filepath(fnode)
        fdir = fpath.parent
        logging.info("Extacting text for %s", fpath)
        result = extractText(fpath, fdir/"text.txt", replace=True)
        if 'error' in result:
            logging.error(result['error'])

        result = fileInspection(fnode)
        if 'error' in result:
            logging.error(result['error'])

        if 'data' in result:
            copyUserKeys(result['data'], fnode)

        fnode.save()

        copyMetaKeys(fnode, item)
        item.save()

    # TODO accumulate results for feedback
    return result


def addDocumentNodeFromFile(graph, source):
    '''
    Add File and Document nodes from an external source file

    Returns the Document node or error as response dict
    return: {status:ok, document}|{status:exists, document}|{status:error, error}
    '''

    #
    # File node
    #

    # If we were unable to create a file node report the error
    result = addFile(graph, source)
    if result['status'] == 'error':
        if 'error' in result:
            logging.error(result['error'])
        return result

    fnode = result['node']

    # if the file node is already in the DB the document node
    # might be too.
    if result['status'] == 'exists':
        # the file node already exists so grab and return the document node
        # TODO check the following
        dnode = fnode.inN('n.kind = "Document"').one
        if dnode is not None:
            logging.debug("Returning existing Document node")
            return {'status':'exists', 'document':dnode}

        # If the file node was already in the DB don't extract data again
        # just assume it's all in fnode. Other functions will deal with
        # re-extracting data for existing nodes
        fdata = fnode.data.copy()

    else:
        # File node is new
        fpath = graph.filepath(fnode)
        fdir = fpath.parent

        # Extract the text
        result = extractText(fpath, fdir/"text.txt", replace=False)
        if 'error' in result:
            logging.error(result['error'])

        result = fileInspection(fnode)
        if 'error' in result:
            logging.error(result['error'])

        if 'data' in result:
            copyUserKeys(result['data'], fnode)
        fnode.save()
        logging.debug("Created new File node %s",fnode)

    #
    # Document node
    #

    # Based on the file inspection determine the document type and copy some info across
    dnode = graph.Node('Document')
    copyMetaKeys(fnode, dnode)

    # fetchMeta also saves dnode, but just in case it fails save it now
    dnode.save()
    fetchMeta(dnode)

    # create edge Document->File
    e=graph.Edge(dnode,'Attached',fnode)
    e['order'] = 0
    e.save()
    logging.debug("Created new node %s",dnode)

    return {'status':'ok', 'document':dnode}

# --------------------------------------------------------------------------
# Low level

def addFileStats(filenode, source):
    '''
    Add basic file stats to a node
    '''

    # Used on file import
    # Also used to update stats after annotation

    ext = source.suffix.lower()
    filenode['ext'] = ext

    stat = source.stat()
    filenode['size'] = stat.st_size
    filenode['ctime'] = stat.st_ctime
    filenode['mtime'] = stat.st_mtime

    mime = mimetypes.guess_type(source.as_posix())
    filenode['mime_type'] = mime[0]

    filehash = hashFile(source)
    filenode['blake2b'] = filehash


def addFile(graph, source, allow_duplicates=False):
    '''
    Add binary file and File node to database.
    Include some basic metadata such as size.
    Return link to File node

    If file already exists in DB just return node
    return: {status:ok, node}|{status:exists, node}|{status:error, error}
    '''

    # By default treat paths as type Path
    source = Path(source)

    # if source is not a file skip the process
    if not os.path.isfile(source.as_posix()):
        logging.warning("Ignoring non-file object: %s", source)
        return {'status':'error', 'error':'non-file object: %s'%source}

    filehash = hashFile(source)

    # check to see if file already in DB using the hash
    if not allow_duplicates:
        filenode = graph.fetch('(n:File)', WHERE='n.data.blake2b = :hash', hash=filehash).one
        if filenode is not None:
            logging.warning("File '%s' already in DB as %s", source, filehash)
            return {'status':'exists', 'node':filenode}

    # create a new filenode, defer saving till end
    filenode = graph.Node('File')

    addFileStats(filenode, source)

    target = graph.filepath(filenode)
    targetdir = target.parent

    if targetdir.exists() and target.exists():
        logging.error("File '%s' already exists! (uid clash?)", target.as_posix())
        return {'status':'error', 'error':"File '%s' already exists!"%target.as_posix()}

    if not targetdir.exists():
        targetdir.mkdir(parents=True)

    atomicCopy(source, target)
    filenode.save()

    return {'status':'ok', 'node':filenode}


def saveAnnotated(fnode, content):
    '''
    Save new content (e.g. an annotated PDF) for File node fnode, return the File node written.

    The original file is never changed: content goes into its annotated copy
    (File -Annotated-> File), created on first save. If fnode is itself an annotated
    copy it is updated. The file is replaced atomically.
    '''
    graph = fnode.graph
    with graph.transaction():
        # find or create the annotated copy in one transaction so concurrent saves agree
        if len(fnode.inE('e.kind = "Annotated"')) > 0:
            anode = fnode
        else:
            anode = fnode.outN('e.kind = "Annotated"').one
            if anode is None:
                logging.info("Creating annotated copy of %s", fnode['uid'])
                out = addFile(graph, graph.filepath(fnode), allow_duplicates=True)
                if out['status'] == 'error':
                    raise BaseAppException(f"Unable to create annotated copy: {out['error']}")
                anode = out['node']
                graph.Edge(fnode, 'Annotated', anode).save()

    apath = graph.filepath(anode)
    atomicWrite(apath, content)

    with graph.transaction():
        addFileStats(anode, apath)
        anode.save()
    updatePostEdit(anode)

    dnode = getDocumentFromNode(anode)
    if dnode is not None and 'annotate' in dnode:
        # Update the shared annotation folder
        files.pushAnnotated(dnode)
    return anode

# --------------------------------------------------------------------------
def deleteFileNodeAndFile(filenode):
    '''
    Delete file linked to from File node.
    Also delete File node from Database, silently removing edges.
    '''
    graph = filenode.graph

    target = graph.filepath(filenode)
    targetdir = target.parent

    if targetdir.exists() and target.exists():
        shutil.move(targetdir, graph.trashpath)
    else:
        logging.error("File '%s' doesn't exist! (skippig delete)", target.as_posix())
        return {'status':'error', 'error':"File '%s' doesn't exist!"%target.as_posix()}
    filenode.delete(disconnect=True)
    return {'status':'ok'}

# --------------------------------------------------------------------------
class DeleteAction:
    '''
    Hold specific delete actions to process
    '''
    def __init__(self, cmd, item = None, desc = ''):
        self.cmd = cmd
        self.item = item
        self.desc = desc
    def __repr__(self):
        return f"DeleteAction('{self.cmd}', '{self.item.get('uid','?')}', '{self.desc}')"

def deleteActions(item):
    '''
    Collect actions to delete each node and edge kind.
    User facing method to give a chance for verification.
    '''
    # N.B. Deletion is tricky with lots of consequences
    # Collect together actions so user can verify
    # Heal local neighbourhood
    # Order of operations matters

    kind = item['kind']

    actions = []

    #
    # NODES
    #
    if kind == 'Document':
        # Remove from annotation dir if in use
        if 'annotate' in item:
            actions.append(DeleteAction('deannotate', item, 'Remove file from annotation dir'))

        # Now delete actual Document node
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))

        # Attached files should be deleted.
        # Also any annotated files (attached to the Files)
        actioned = []
        for fnode in item.outN('n.kind = "File"'):
            actions.append(DeleteAction('deletefile', fnode, f'Delete attached File {fnode["uid"]}'))
            actioned.append(fnode)

            for anode in fnode.outN('e.kind = "Annotated"'):
                actions.append(DeleteAction('deletefile', anode, f'Delete annotated File {anode["uid"]}'))
                actioned.append(anode)

        # Remove attached Missing items if it is to be orphaned
        for mnode in item.outN('n.kind = "Missing"'):
            if mnode.bothE(COUNT=True)==1:
                actions.append(DeleteAction('deletenode', mnode, f'Delete orphaned Missing node {mnode["uid"]}'))
                actioned.append(mnode)

        # Update caches on attached nodes (unused kinds get ignored)
        for g in item.bothN():
            if g not in actioned:
                actions.append(DeleteAction('updatevar', g, f'Update cache for {g["kind"]}:{g["uid"]}'))

    elif kind == 'Person':
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))
        # LinkOrCreate people on documents
        for dnode in item.inN('n.kind = "Document"'):
            actions.append(DeleteAction('relinkpeople', dnode, f'Relink people of {dnode["uid"]}'))

    elif kind == 'Source':
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))
        # LinkOrCreate Source on documents
        for dnode in item.inN('n.kind = "Document"'):
            actions.append(DeleteAction('relinksource', dnode, f'Relink source of {dnode["uid"]}'))

    elif kind == 'Group':
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))

    elif kind == 'File':
        # Delete annotated version
        dnode = getDocumentParent(item)
        if 'annotate' in dnode:
            actions.append(DeleteAction('deannotate', dnode, 'Remove file from annotation dir'))

        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))
        # TODO fix others to append

        for anode in item.outN('e.kind = "Annotated"'):
            actions.append(DeleteAction('deletefile', anode, f'Delete annotated File {item["uid"]}'))


        n = dnode
        actions.append(DeleteAction('reorderfiles', n, f'Update order for files of {n["kind"]}:{n["uid"]}'))
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'Missing':
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))
        # Regenerate cite links on connected
        for dnode in item.inN('n.kind = "Document"'):
            actions.append(DeleteAction('recite', dnode, f'Redo citations for {dnode["uid"]}'))

    elif kind == 'User':
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))
        # Delete attached spaces
        for snode in item.outN('n.kind = "Space"'):
            actions.append(DeleteAction('deletenode', snode, f'Delete Space node {snode["uid"]}'))

    elif kind == 'Space':
        # Every user keeps exactly one scratch space
        if item.get('scratch', False):
            raise ValidationException("The scratch space can't be deleted")
        actions.append(DeleteAction('deletenode', item, f'Delete current {item["kind"]} node'))

    #
    # EDGES
    #
    elif kind == 'In':
        # Document -IN-> Group
        actions.append(DeleteAction('deleteedge', item, f'Delete current {item["kind"]} edge'))
        n = item.end
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'From':
        # Document -From-> Source
        actions.append(DeleteAction('deleteedge', item, f'Delete current {item["kind"]} edge'))
        actions.append(DeleteAction('relinksource', item.start, f'Relink Source of {item["startuid"]}'))
        n = item.end
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'Author':
        # Document -Author-> Person
        actions.append(DeleteAction('deleteedge', item, f'Delete current {item["kind"]} edge'))
        actions.append(DeleteAction('relinkpeople', item.start, f'Relink people of {item["startuid"]}'))
        n = item.end
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'Editor':
        # Document -Editor-> Person
        actions.append(DeleteAction('deleteedge', item, f'Delete current {item["kind"]} edge'))
        actions.append(DeleteAction('relinkpeople', item.start, f'Relink people of {item["startuid"]}'))
        n = item.end
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'Attached':
        # Document -Attached-> File
        dnode = item.start
        if 'annotate' in dnode:
            actions.append(DeleteAction('deannotate', dnode, 'Remove file from annotation dir'))

        n = item.end
        actions.append(DeleteAction('deletefile', n, f'Delete attached File {n["uid"]}'))
        for anode in item.end.outN('e.kind = "Annotated"'):
            actions.append(DeleteAction('deletefile', anode, f'Delete annotated File {anode["uid"]}'))

        n = dnode
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'Cite':
        # Document -Cite-> Document
        # Document -Cite-> Missing
        actions.append(DeleteAction('deleteedge', item, f'Delete current {item["kind"]} edge'))
        actions.append(DeleteAction('recite', item.start, f'Redo citations for {item["startuid"]}'))
        n = item.end
        if n['kind'] == "Missing" and n.bothE(COUNT=True)==1:
            actions.append(DeleteAction('deletenode', n, f'Delete orphaned Missing node {n["uid"]}'))

    elif kind == 'Annotated':
        # File -Annotated-> File
        dnode = getDocumentParent(item.start)
        if 'annotate' in dnode:
            actions.append(DeleteAction('deannotate', dnode, 'Remove file from annotation dir'))

        n = item.end
        actions.append(DeleteAction('deletefile', n, f'Delete attached File {n["uid"]}'))

        n = dnode
        actions.append(DeleteAction('updatevar', n, f'Update cache for {n["kind"]}:{n["uid"]}'))

    elif kind == 'Has':
        # User -Has-> Space
        n = item.end
        actions.append(DeleteAction('deletenode', n, f'Delete Space node {n["uid"]}'))

    else:
        pass

    return actions

def doDeleteActions(actions):
    '''
    Perform delete actions in sequence as provided by deleteActions()
    '''
    for action in actions:
        logging.debug(action.desc)

        if action.cmd == 'deletenode':
            action.item.delete(disconnect=True)

        elif action.cmd == 'deleteedge':
            action.item.delete()

        elif action.cmd == 'deletefile':
            deleteFileNodeAndFile(action.item)

        elif action.cmd == 'deannotate':
            files.pullAnnotated(action.item, remove=True)

        elif action.cmd == 'relinkpeople':
            linkOrCreatePeople(action.item)

        elif action.cmd == 'relinksource':
            linkOrCreateSource(action.item)

        elif action.cmd == 'updatevar':
            if action.item['kind'] == 'Person':
                updateVarPerson(action.item)
            elif action.item['kind'] == 'Source':
                updateVarSource(action.item)
            elif action.item['kind'] == 'Missing':
                updateVarMissing(action.item)
            elif action.item['kind'] == 'File':
                updateVarFile(action.item)
            elif action.item['kind'] == 'Document':
                updateVarDocument(action.item)
            action.item.save()

        elif action.cmd == 'recite':
            relinkCitations(action.item)

        elif action.cmd == 'reorderfiles':
            es = action.item.outE('e.kind == "Attached"')

            # Sort according to order, if missing put at end
            ess = [(e.get('order',1000), e) for e in es]
            ess.sort(key=lambda x:x[0])
            for new_order, oe in enumerate(ess):
                old_order,e = oe
                if new_order != old_order:
                    e['order'] = new_order
                    e.save()

        else:
            raise Exception(f'Unknown delete action {action.cmd}')


# --------------------------------------------------------------------------
def extractText(source, destination, replace=False):
    '''
    Run Eeks
    Extract text of <source> to <destination> if it doesn't exist or <replace>=True.
    <source> and <destination> are both Path's
    '''

    if destination.exists() and not replace:
        logging.info('Text file %s already exists, skipping extraction', destination)
        return {'status':'skipped'}

    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    result = eek.runEeks('Extract Text', source, destination)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>

    return result

# --------------------------------------------------------------------------
def fileInspection(filenode):
    '''
    Run Eeks
    Extract extra info from either binary or text of file into filenode
    e.g. number of pages, DOI, arxiv number etc
    '''

    source = filenode.graph.filepath(filenode)
    text = filenode.graph.textpath(filenode)

    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    result = eek.runEeks('File Inspection', source, text)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>

    return result

# --------------------------------------------------------------------------
def metaDiscovery(documentnode):
    '''
    Run Eeks
    Discover and populate meta info for ducument
    '''

    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    result = eek.runEeks('Meta Discovery', documentnode)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>

    return result


#
# Citations
#

def stripAccents(s):
    '''
    Replace accented characters with non-accented ones
    '''
    # this one seems weird to deal with, strip it out
    out = s.replace(' ́','')
    out = ''.join( [c for c in unicodedata.normalize('NFD', out)
                  if unicodedata.category(c) != 'Mn'])
    #out = out.encode('ascii',errors='ignore').decode()
    return out

def nranges(m):
    '''
    Function to use in re.sub to expand numeric ranges
    Part of citation parsing
    '''
    inside = m.group(1)
    out = []
    for bit in inside.split(','):
        bit=bit.strip()
        so = re.match(r'^\d+$', bit)
        if so:
            out.append(bit)
            continue
        so = re.match(r'^(\d+)[-–](\d+)$', bit)
        if so:
            start = int(so.group(1))
            end = int(so.group(2))
            for r in range(start,end+1):
                out.append(str(r))
            continue
        out.append(bit)
    return '[' + ','.join(out) + ']'

def splitCitesRefs(raw):
    '''
    Split citation information into cites and refs strings
    Part of citation parsing
    '''
    # if there is a line beginnig with == use that
    bits = re.split('\n==',raw, 1)
    if len(bits)>1:
        # split was successful
        citess = bits[0]
        refss = bits[1]
    else:
        # look for line begining with [ as the break
        bits = re.split(r'\n\[',raw, 1)
        citess = bits[0]
        if len(bits)>1:
            refss = '['+bits[1]
        else:
            # there is no break
            refss = ''

    return citess, refss

def splitCites(text):
    '''
    Split up each citation and expand out numeric ranges
    Part of citation parsing
    '''
    # clean up cites
    cites = []
    for cite in re.split('--+',text):
        # collapse multiple spaces
        cite = re.sub(r'[\ \t]+',' ', cite.strip())
        cite = re.sub(r'\[([\d\-–, ]+)\]', nranges, cite)
        cite = re.sub(r'\n{1}',' ', cite)
        cites.append(cite)

    return cites

def guessKey(R):
    '''
    Guess year, name and page to form citekey
    Part of citation parsing
    '''
    # find year, name, and page
    year=''
    name=''
    page=''
    ref = R['ref']
    ref = re.sub(r'\n',' ', ref)
    so = re.search(r'arXiv:(\d+\.\d+)', ref)
    if so:
        year = '20'+so.group(1)[:2]
        page = re.sub(r'\.','',so.group(1))

    so = re.search('([a-zA-Z]){3,}', stripAccents(ref))
    if so:
        name = so.group(0).lower()

    so = re.search(r'(19\d\d|20\d\d)',ref)
    if len(year)==0 and so:
        year = so.group(0)
        if int(year) > 2025:
            year = ''

    so = re.search(r'(\d+)\s*[-––]+\s*\d+', ref)
    if len(page)==0 and so:
        page = so.group(1)

    so = re.search(r'(\d+)\s*\((20|19)\d\d', ref)
    if len(page)==0 and so:
        page = so.group(1)

    so = re.search(r'\((20|19)\d\d\)\s*(\d+)\.', ref)
    if len(page)==0 and so:
        page = so.group(1)

    ref = re.sub(r'\n',' ', ref)
    R['year'] = year
    R['name'] = name
    R['page'] = page
    R['key'] = f'{year}{name[:3]}{page[-3:]}'

def splitRefs(text):
    '''
    Split up each ref and guess year, name and page for key
    Part of citation parsing
    '''
    refs = []
    ck = ''
    for r in re.split(r'(?===|\[\d+\])',text):
        r = r.strip()
        if len(r)==0:
            continue
        if r[:2]=='==':
            # this is a citekey for the next item
            ck = r[2:]
            continue
        else:
            so = re.search(r'\[(\d+)\](.*)',r)
            if so:
                ref = {'key':ck.strip(), 'local':int(so.group(1)), 'ref':so.group(2).strip()}
                refs.append(ref)
            # reset citekey for next item
            ck = ''

    refs.sort(key=lambda r:r['local'])

    for ref in refs:
        guessKey(ref)

    return refs


def parseCitations(data):
    '''
    Parse citation data field of the form:

    blurb1 [1]
    ---
    blurb2 [2]

    ==2013jo23[1] reference1
    ==2020bob11122[2] reference2

    to

    {'2013jo23':{
        'context':['blurb1 [2013jo23]'],
        'reference':'reference1'},
     '2020bob11122':{
        'context':['blurb2 [2020bob11122]'],
        'reference':'reference2'},
    }
    '''

    cite2ref={}
    local2cite={}
    citations={}

    pieces = re.split('==', data)

    # parse the labels and references
    # skip everything before first ==
    for p in pieces[1:]:
        so=re.search(r'(?P<citekey>[^[]+)\[(?P<localkey>[^\]]+)\](?P<ref>.+)', p)
        if so:
            citekey=so.group('citekey').strip()
            localkey=so.group('localkey').strip()
            ref=so.group('ref').strip()
            cite2ref[citekey]=ref
            local2cite[localkey]=citekey

    # parse the snippets
    chunks = []
    for chunk in re.split(r'(?m)^\s*-{2,}\s*$', pieces[0]):
        chunk = chunk.strip()
        bits = re.split(r'(\[[^\]]+\])', chunk)
        context = []
        cites = []
        for b in bits:
            if '[' in b:
                localkeys = re.split(r'\s*,\s*', b[1:-1])
                convertedkeys = []
                for k in localkeys:
                    if k in local2cite:
                        c = local2cite[k]
                        convertedkeys.append('=='+c)
                        cites.append(c)
                    else:
                        convertedkeys.append(k+'?')
                context.append('['+','.join(convertedkeys)+']')

            elif b.strip()=='':
                pass

            else:
                context.append(b)

        context = ''.join(context)

        for c in cites:
            if c in citations:
                citations[c]['context'].append(context)
            else:
                citations[c]={'context':[context], 'reference':cite2ref[c]}

    return citations

def cleanCitations(raw):
    '''
    Clean up text to help with citation import
    - expand ranges
    - collapse extra spaces
    - guess citation keys
    '''

    citess, refss = splitCitesRefs(raw)
    cites = splitCites(citess)
    refs = splitRefs(refss)

    clean = '\n--\n'.join(cites)+'\n\n'
    for ref in refs:
        clean+='=={key} [{local}] {ref}\n'.format(**ref)

    return clean

def relinkCitations(node):
    '''
    Relink the citations based on the 'citations' field of a Document node
    '''
    # Citation links we want
    citations = parseCitations(node.get('citations',''))

    # Citation links we have
    citeedges = node.outE('e.kind = "Cite"')

    # Collect existing cite links that are still relevant
    # Remove if redundant or duplicate
    existing = {}
    for e in citeedges:
        target = e.end
        citekey = target['citekey']
        if citekey not in citations or citekey in existing:
            # Remove link
            e.delete()

            # Remove target if Missing and unlinked
            if target['kind'] == 'Missing' and target.inE(COUNT=True)==0:
                target.delete()

        else:
            existing[citekey] = (e,target)


    g = node.graph
    for citekey, data in citations.items():
        dnode = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey', citekey=citekey).one
        mnode = g.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey', citekey=citekey).one
        check = None

        # Ensure intended target of edge is correct
        if dnode is not None:
            # target is a Document in database
            target = dnode
        else:
            # Target is a Missing item
            if mnode is not None:
                # There is an existing Missing item
                target = mnode
            else:
                # Create new Missing item
                target = g.Node('Missing', citekey=citekey)
            # Update reference
            target['reference'] = data['reference']
            target.save()

        # Ensure edge is linked correctly
        if citekey in existing:
            e,n = existing[citekey]
            # Update context of edge
            e['context'] = data['context']
            # Fix up end point if necessary
            if n['uid'] != target['uid']:
                # Record old target in case it needs deletion later
                check = n['uid']
                e['enduid'] = target['uid']
            e.save()

        else:
            # Create new edge to target
            g.Edge(node, 'Cite', target, context=data['context']).save()

        # Remove any orphaned Missing items
        for n in [check, mnode]:
            if n is not None and n['kind']=='Missing' and n.inE(COUNT=True)==0:
                n.delete()

    # TODO update all affected Document nodes too?

#
# FTS
#
def ftsDocument(n):
    data = {}
    data['ty'] = n.get('type','')
    data['ki'] = n.get('kind','')
    data['ci'] = n.get('citekey','')
    data['ti'] = n.get('title','')
    data['ab'] = n.get('abstract','')
    authors = n.outN('e.data.kind="Author"', SORT='e.data.order')|n.outN('e.data.kind="Editor"', SORT='e.data.order')
    data['na'] = ' '.join(['{} {}'.format(' '.join(a.get('given',[])), a.get('family','')) for a in authors])
    data['gr'] = ' '.join([g['name'] for g in n.outN('n.data.kind="Group"')])
    data['re'] = formatReference(n)['plain']
    data['an'] = n.get('annotate','')
    mime = ''
    fnode = n.outN('n.kind = "File"', ORDER='e.data.order').one
    if fnode is not None:
        mime = fnode.get('mime_type','')
    data['mi'] = mime
    data['ra'] = str(n.get('rating','0'))
    return data

def ftsPerson(n):
    data = {}
    fullname = '{} {}'.format(' '.join(n.get('given',[])), n.get('family',''))
    data['na'] = fullname
    data['fa'] = n.get('family','')
    data['ki'] = n.get('kind','')
    return data

def ftsSource(n):
    data = {}
    data['ty'] = n.get('type','')
    data['na'] = n.get('name','')
    data['ki'] = n.get('kind','')
    return data

def ftsGroup(n):
    data = {}
    data['na'] = n.get('name','')
    data['ki'] = n.get('kind','')
    return data

def ftsMissing(n):
    data = {}
    data['ci'] = n.get('citekey','')
    data['re'] = n.get('reference','')
    data['ki'] = n.get('kind','')
    return data

#
# Var - auxilary variables stored in db
#
def updateVarPerson(n):
    # NB the brackets below!
    # (there is an AND condition with node uid prepended, this has tighter binding than OR)
    ndocs = n.inE('(e.kind="Author" OR e.kind="Editor")', COUNT=True)
    n['var_doc_count'] = ndocs
    n['var_name'] = ' '.join(n.get('given',''))+' '+n.get('family','')

def updateVarSource(n):
    ndocs = n.inE('e.kind="From"', COUNT=True)
    n['var_doc_count'] = ndocs

def updateVarGroup(n):
    ndocs = n.inE('e.kind="In"', COUNT=True)
    n['var_doc_count'] = ndocs

def updateVarMissing(n):
    ndocs = n.inE('e.kind="Cite"', COUNT=True)
    n['var_cite_count'] = ndocs

def updateVarFile(n):
    # look for annotated version
    af = n.outN('e.kind = "Annotated"').one
    if af is not None:
        n['var_annotuid']=af['uid']

def updateVarDocument(n):
    n['var_ref'] = formatReference(n)

    # Base icons etc on first file
    # default icon
    fdata = {}
    # fdata['icon']='Unknown.svg'
    f = n.outN('n.kind=="File"', ORDER='e.data.order').one

    # TODO first update file node
    if f is not None:
        # main file associated with this document for link from icon
        # either file[0] or the annotated version
        if 'var_annotuid' in f:
            fdata['uid']=f['var_annotuid']
            fdata['annotated'] = True
        else:
            fdata['uid']=f['uid']


        pages = f.get('pages',0)
        fdata['pages'] = pages

    n['var_file'] = fdata
    # TODO flatten var_file?
    # TODO search should add the list of files (separate to be clean?)
    # n['var_files'] = files

def updatePostEdit(node):
    '''
    Update temporary variables and search fts after an edit
    '''
    K = node['kind']

    if K=='Person':
        updateVarPerson(node)
        node.save()
        node.updatefts(**ftsPerson(node))

    elif K=='Source':
        # nothing to update on edit
        updateVarSource(node)
        node.save()
        node.updatefts(**ftsSource(node))

    elif K=='Group':
        # nothing to update on edit
        updateVarGroup(node)
        node.save()
        node.updatefts(**ftsGroup(node))

    elif K=='Missing':
        # nothing to update on edit
        updateVarMissing(node)
        node.save()
        node.updatefts(**ftsMissing(node))

    elif K=='File':
        of = node.inN('e.kind = "Annotated"').one
        if of is not None:
            # this is an annotated file, of=original file
            # update the base file with var_annotuid
            updateVarFile(of)
            of.save()
            dn = of.inN('n.kind = "Document"').one

        else:
            # this is a non-annotated file
            # add uid to annotated file if present
            updateVarFile(node)
            node.save()
            dn = node.inN('n.kind = "Document"').one

        # now update the document
        if dn is not None:
            updateVarDocument(dn)
            dn.save()

    elif K=='Document':

        # update linked nodes
        for n in node.outN('n.kind = "Person"'):
            updateVarPerson(n)
            n.save()
            n.updatefts(**ftsPerson(n))
        for n in node.outN('n.kind = "Group"'):
            updateVarGroup(n)
            n.save()
            n.updatefts(**ftsGroup(n))
        for n in node.outN('n.kind = "Missing"'):
            updateVarMissing(n)
            n.save()
            n.updatefts(**ftsMissing(n))
        for n in node.outN('n.kind = "Source"'):
            updateVarSource(n)
            n.save()
            n.updatefts(**ftsSource(n))
        for n in node.outN('n.kind = "File"'):
            updateVarFile(n)
            n.save()

        updateVarDocument(node)
        node.save()
        node.updatefts(**ftsDocument(node))

    # TODO update edges

def rebuildFTSCaches(G):
    '''
    Rebuild the FTS search indices and node caches
    Expensive.
    '''

    # Drop FTS tables
    G.resetfts(nodefields=G.FTSnodefields, edgefields=G.FTSedgefields)

    # Now rebuild everything
    nodes = G.fetch('(n)')
    for node in nodes:
        updatePostEdit(node)

def getIcon(n):

    # default icon if unknown
    icon = "Unknown.svg"

    if 'kind' not in n:
        icon="None.svg"
    elif n['kind'] == 'Person':
        icon = "Person.svg"
    elif n['kind'] == 'Group':
        icon = "Group.svg"
    elif n['kind'] == 'Missing':
        icon = "Unknown.svg"
    elif n['kind'] == 'Source':
        icon = "Source.svg"
    if n['kind'] == 'Document':

        f = n.outN('n.kind=="File"', ORDER='e.data.order').one

        if f is not None and 'type' in n:
            pages = f.get('pages',0)
            if n['type']=='preprint':
                if pages <=5:
                    icon='Preprint1.svg'
                elif pages <=10:
                    icon='Preprint2.svg'
                elif pages <=15:
                    icon='Preprint3.svg'
                else:
                    icon='Preprint4.svg'
            elif n['type']=='article':
                if pages <=5:
                    icon='Paper1.svg'
                elif pages <=10:
                    icon='Paper2.svg'
                elif pages <=15:
                    icon='Paper3.svg'
                else:
                    icon='Paper4.svg'
            elif n['type']in ['book','thesis']:
                icon='Book.svg'

    return icon

# ===============================================================================
if __name__ == "__main__":
    pass
    # for debugging ...
    # g = OokGraph('../sample50.ook/graph.db')

    # eek.CollectEeks(g.ookeekdir)
