from pathlib import Path
import sys, os, configparser, subprocess, shutil
import importlib.util
import re, ast, inspect, mimetypes
import cerberus
import hashlib, base64
from . import graphydb, eek

import logging

NODE_SCHEMAS = {
    '_BASE':{
        'uid':{'type':'string', 'required': True},
        'kind':{'type':'string', 'required': True,
                'allowed':['Document','Person','Group','File','Source']},
        'mtime':{'type':'float', 'required': True, 'coerce': float},
        'ctime':{'type':'float', 'required': True, 'coerce': float},
    },
    'Document':{
        'type':{'type':'string', 'required': True,
                'allowed':['preprint', 'inproceedings', 'article', 'book', 'pdfthesis', 'techreport']}, # XXX limited
        'year':{'type':'integer', 'coerce': int},
        'address':{'type':'string'},
        'doi':{'type':'string'},
        'times_read':{'type':'integer', 'coerce': int},
        'citekey':{'type':'string'},
        'publisher':{'type':'string'},
        'eprinttype':{'type':'string'},
        'volume':{'type':'string', 'coerce': str},
        'eprint':{'type':'string', 'coerce': str},
        'urls':{'type':'list', 'schema': {'type': 'string', 'coerce': str}},
        'notes':{'type':'string'},
        'title':{'type':'string'},
        'abstract':{'type':'string'},
        'number':{'type':'string', 'coerce': str},
        'rating':{'type':'integer', 'min':1, 'max':5, 'coerce': int}, # XXX check current range
        'startpage':{'type':'string', 'coerce': str},
        'issn':{'type':'string', 'coerce': str},
        'isbn':{'type':'string', 'coerce': str},
        'endpage':{'type':'string', 'coerce': str},
        'papersuuid':{'type':'string'},
        'xxx_editor_string':{'type':'string'},
        'xxx_author_string':{'type':'string'},
        'citations':{'type':'string', 'coerce': str},
    },
    'Person':{
        'given':{'type':'list', 'schema': {'type': 'string', 'coerce': str} },
        'family':{'type':'string'},
        'papersuuid':{'type':'string'},
    },
    'Source':{
        'abbreviation':{'type':'string'},
        'summary':{'type':'string'},
        'citekey_base':{'type':'string'},
        'publisher':{'type':'string'},
        'place':{'type':'string'},
        'title':{'type':'string'},
        'papersuuid':{'type':'string'},
    },
    'Group':{
        'name':{'type':'string'},
    },
    'File':{
        'size':{'type':'float', 'coerce': float}, # XXX check
        'mime_type':{'type':'string'},
        'md5':{'type':'string'},
        'path':{'type':'string'},
        'pages':{'type':'integer', 'coerce': int},
        'paperspath':{'type':'string'},
        'papersuuid':{'type':'string'},
    },
    'Missing':{
        'reference':{'type':'string', 'coerce': str},
        },
}

EDGE_SCHEMAS = {

    '_BASE':{
        'uid':{'type':'string', 'required': True},
        'kind':{'type':'string', 'required': True,
                'allowed':['In','Author','Editor','From','Attached']},
        'mtime':{'type':'float', 'required': True, 'coerce': float},
        'ctime':{'type':'float', 'required': True, 'coerce': float},
        'startuid':{'type':'string', 'required': True},
        'enduid':{'type':'string', 'required': True},
    },
    'In':{
    },
   'From':{
   },
    'Author':{
        'order':{'type':'integer', 'min':1, 'coerce': int},
    },
    'Editor':{
        'order':{'type':'integer', 'min':1, 'coerce': int},
    },
    'Attached':{
        'order':{'type':'integer', 'min':1, 'coerce': int},
    },
    'Cite':{
        'context':{'type':'list',  'schema': {'type': 'string', 'coerce': str}},
    },
}

#
# General
#

# add some path methods
class OokGraph(graphydb.Graph):

    def __init__(self, path=':memory:'):

        if path==':memory:':
            raise Exception('graph cannot be in memory only!')

        super().__init__(path)

        if sys.platform in ['darwin']:
            self.ookdir = Path("~/Library/Application Support/Ook").expanduser()
        else:
            self.ookdir = Path("~/.ook").expanduser()

        appdir = Path(inspect.stack()[-1][1]).parent
        self.eekdir = Path(self.ookdir/"Eeks")

        # Assumed to exist:
        self.ookeekdir = appdir/"eeks"

        self.dbdirpath = Path(path).parent.resolve()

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




def hashFile(path, blocksize=1024 * 512):
    '''
    Compute BLAKE2b hash of file
    '''
    # Block size directly depends on the block size of your filesystem
    # to avoid performances issues
    filehash = hashlib.blake2b(digest_size=20)
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(blocksize), b''):
            filehash.update(chunk)

    # compress by encoding in more characters
    # final .decode() converts to ascii from bytes
    comp = base64.b32encode(filehash.digest()).decode()

    return comp

# these fields do not show up as editable
skipfields=['uid','ctime','mtime', 'startuid', 'enduid']

class EditValidateError(Exception):
    pass

def parse(text):
    parsed={}
    pieces=re.split(r'(@@\S+)', text)

    while len(pieces)>0:
        p1 = pieces.pop(0)
        if not p1.startswith("@@"):
            continue
        key = p1[2:]
        value = pieces.pop(0).strip()
        try:
            value = ast.literal_eval(value)
        except SyntaxError:
            pass
        except ValueError:
            pass

        parsed[key]=value

    if 'kind' not in parsed:
        raise EditValidateError({'kind':['field "kind" must be present']})
    kind = parsed['kind']

    if kind in NODE_SCHEMAS:
        schema = NODE_SCHEMAS[kind]
    elif kind in EDGE_SCHEMAS:
        schema = EDGE_SCHEMAS[kind]
    else:
        raise EditValidateError({'kind': ['value "{}" not recognised'.format(kind)]})

    # Add the schema requirement for 'kind' so validator passes
    schema['kind'] = {'type':'string'}

    v = cerberus.Validator(schema)

    passed = v.validate(parsed)
    if not passed:
        raise EditValidateError(v.errors)

    return v.document

def unparse(data):
    out=[]
    for key,value in data.items():
        if key in skipfields:
            continue
        if isinstance(value, str) and '\n' in value:
            out.append('@@{}\n{}'.format(key, value))
        else:
            out.append('@@{} {}'.format(key, value))

    return '\n'.join(out)


def getAuthorList(n):
    author_list = []
    authors = n.outN('e.kind=="Author"', ORDER='e.data.order')
    for author in authors:
        author_summary = {
            'family': author['family'],
            'given': author['given'],
            'full': ' '.join(author['given'])+' '+author['family'],
            'count': author.inE('e.kind="Author"', COUNT=True),
            'uid': author['uid'],
        }
        author_list.append(author_summary)
    return author_list


# --------------------------------------------------------------------------
# Low level
def addFile(graph, source):
    '''
    Add binary file and File node to database.
    Include some basic metadata such as size.
    Return link to File node

    If file already exists in DB just return node
    return: {status:ok, node}|{status:exists, node}|{status:error, error}
    '''

    config = Config(Path(graph.path).parent)

    # By default treat paths as type Path
    source = Path(source)

    # if source is not a file skip the process
    if not os.path.isfile(source.as_posix()):
        logging.warning("Ignoring non-file object: %s", source)
        return {'status':'error', 'error':'non-file object: %s'%source}

    filehash = hashFile(source.as_posix())

    # check to see if file already in DB using the hash
    filenode = graph.fetch('(n:File)', WHERE='n.data.blake2b = :hash', hash=filehash).one
    if filenode is not None:
        logging.warning("File '%s' already in DB as %s", source, filehash)
        return {'status':'exists', 'node':filenode}

    # create a new filenode, defer saving till end
    filenode = graph.Node('File', blake2b=filehash)

    ext = source.suffix.lower()
    filenode['ext'] = ext

    # get some basic stats for the file
    stat = source.stat()
    filenode['size'] = stat.st_size
    filenode['ctime'] = stat.st_ctime

    mime = mimetypes.guess_type(source.as_posix())
    filenode['mime_type'] = mime[0]

    target = graph.filepath(filenode)
    targetdir = target.parent

    if not targetdir.exists():
        targetdir.mkdir(parents=True)

    if target.exists():
        logging.error("File '%s' already exists! (uid clash?)", target.as_posix())
        return {'status':'error', 'error':"File '%s' already exists!"%target.as_posix()}

    shutil.copyfile(source, target)
    filenode.save()

    return {'status':'ok', 'node':filenode}

# --------------------------------------------------------------------------
def extractText(source, destination, replace=False):
    '''
    Extract text of <source> to <destination> if it doesn't exist or <replace>=True.
    <source> and <destination> are both Path's
    '''

    if destination.exists() and not replace:
        logging.info('Text file %s already exists, skipping extraction', destination)
        return {'status':'skipped'}

    good = True
    errors = []
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    for e in eek.getEeks('Extract Text'):
        logging.info('Running %s on %s', str(e), source)
        try:
            out = e.run(source, destination)
        except:
            good = False
            err = "Failed to run Eek '{}': {}".format(repr(e), sys.exc_info()[1])
            logging.error(err)
            errors.append(err)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    if good:
        return {'status':'ok'}
    else:
        return {'status':'error', 'error':'; '.join(errors)}

# --------------------------------------------------------------------------
def fileInspection(filenode):
    '''
    Extract extra info from either binary or text of file into filenode
    e.g. number of pages, DOI, arxiv number etc
    '''

    source = filenode.graph.filepath(filenode)
    text = filenode.graph.textpath(filenode)

    good = True
    errors = []
    data = {}
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    for e in eek.getEeks('File Inspection'):
        logging.info('Running %s on %s', str(e), filenode['uid'])
        try:
            out = e.run(source, text)
            data.update(out)
        except:
            good = False
            err = "Failed to run Eek '{}': {}".format(repr(e), sys.exc_info()[1])
            logging.error(err)
            errors.append(err)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    
    #filenode.set(**data)
    #filenode.save()

    if good:
        return {'status':'ok', 'data':data}
    elif len(data)>0:
        return {'status':'partial', 'error':'; '.join(errors), 'data':data}
    else:
        return {'status':'error', 'error':'; '.join(errors)}


# --------------------------------------------------------------------------
def metaDiscovery(documentnode, fromfile=False):
    '''
    Discover and populate meta info for ducument
    '''

    if fromfile:
        # Grab any id's from leading file
        filenode = documentnode.outN('n.kind==File', SORT='e.data.order').one
        # TODO finish

    good = True
    errors = []
    data = {}
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    for e in eek.getEeks('Meta Discovery'):
        logging.info('Running %s on %s', str(e), filenode['uid'])
        try:
            out = e.run(source, text)
            data.update(out)
        except:
            good = False
            err = "Failed to run Eek '{}': {}".format(repr(e), sys.exc_info()[1])
            logging.error(err)
            errors.append(err)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>

    if good:
        return {'status':'ok', 'data':data}
    elif len(data)>0:
        return {'status':'partial', 'error':'; '.join(errors), 'data':data}
    else:
        return {'status':'error', 'error':'; '.join(errors)}


# --------------------------------------------------------------------------
def addFileOLD(source, paths=None):
    '''

    :param source:
    :param paths:
    :return:
    '''

    if not os.path.isfile(source):
        logging.warning("Ignoring non-file object: %s", source)
        return None

    if paths is None:
        paths = Paths()

    filehash = hashFile(source)
    filedir = paths.file(filehash)

    if os.path.exists(filedir):
        logging.warning("File '%s' already in DB as %s", source, filehash)
        return None

    dirs, sourcename, ext = paths.split(source)
    ext = ext.lower()
    if len(ext) > 0:
        ext = ext[1:]

    # this will make the intermediate directories too
    cachedir = paths.cache(filehash)
    os.makedirs(cachedir)

    filename = "%s.%s" % (filehash, ext)
    # XXX the filename can be anything we want: make it meaningfull after metadata discovery, race conditions if rename?

    filepath = os.path.join(filedir, filename)
    shutil.copy2(source, filepath)

    logging.info("Added file '%s' with hash %s", source, filehash)

    stat = os.stat(filepath)
    item = {
        'title': sourcename,  # take the filename as the initial title
        'class': 'misc',  # until we know better, everything is a misc
        '_filehash': filehash,
        '_filepath': paths.relpath(filepath),
        '_filetype': ext,  # take the filetype from the extension for the moment
        '_filesize': stat.st_size,
    }

    # XXX better filetype discovery ... use 'file' ?

    # <><><><><><><><><><><> eek <><><><><><><><><><><><><><><>
    for plugin in eek.FileInspectionEek.getPlugins():
        try:
            out = plugin.run(item, paths)
            item.update(out)
        except:
            logging.error("Failed to run Eek plugin '%s': %s", repr(plugin), sys.exc_info()[1])
    # <><><><><><><><><><><> eek <><><><><><><><><><><><><><><>

    # <><><><><><><><><><><> eek <><><><><><><><><><><><><><><>
    for plugin in eek.MetaDiscoveryEek.getPlugins():
        try:
            result = plugin.run(item)
            item.update(result)
        except:
            logging.error("Failed to run Eek plugin '%s': %s", repr(plugin), sys.exc_info()[1])
    # <><><><><><><><><><><> eek <><><><><><><><><><><><><><><>

    item['_id'] = generateUUID()
    os.makedirs(paths.item(item['_id']))

    saveRevision(item, item['_id'])

    logging.info("Created item %s for file %s", item['_id'], filehash)

def parseCitations(data):

    cite2ref={}
    local2cite={}
    citations={}

    pieces = re.split('==', data)

    # parse the labels and references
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
                localkeys = re.split('\s*,\s*', b[1:-1])
                convertedkeys = []
                for k in localkeys:
                    if k in local2cite:
                        c = local2cite[k]
                        convertedkeys.append(c)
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


#
# FTS
#
def ftsDocument(n):
    data = {}
    data['ti'] = n.get('title','')
    data['ab'] = n.get('abstract','')
    authors = n.outN('e.data.kind="Author"', SORT='e.data.order')
    data['au'] = ' '.join(['{} {}'.format(' '.join(a['given']), a['family']) for a in authors])
    data['gr'] = ' '.join([g['name'] for g in n.outN('n.data.kind="Group"')])
    data['re'] = common.formatReference(n, textonly=True)
    return data

def ftsPerson(n):
    data = {}
    fullname = '{} {}'.format(' '.join(n['given']), n['family'])
    data['na'] = fullname 
    return data

def ftsSource(n):
    data = {}
    data['ti'] = n.get('title','')
    return data

def ftsGroup(n):
    data = {}
    data['na'] = n.get('name','')
    return data



# ===============================================================================
if __name__ == "__main__":
    pass
    # for debugging ...
    # g = OokGraph('../sample50.ook/graph.db')

    # eek.CollectEeks(g.ookeekdir)
    # extractText('tmp/2ZJQQZK205YFTL1PUNLG3XH9H.pdf','tmp/2ZJQQZK205YFTL1PUNLG3XH9H_text.txt')
    # addFile("../alexandria.ook/Files/GE/GELWL03A6V7BIWL5DMSJ2ET5Y.pdf", g, config)
