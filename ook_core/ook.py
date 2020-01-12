from pathlib import Path
import sys, os, configparser, subprocess, shutil
import importlib.util
import re, ast, inspect, mimetypes
import cerberus
import hashlib, base64
from . import graphydb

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
class Config:
    '''
    Object to hold application wide config and paths
    '''

    def __init__(self, dbdirpath):
        if sys.platform in ['darwin']:
            self.ookdir = Path("~/Library/Application Support/Ook").expanduser()
        else:
            self.ookdir = Path("~/.ook").expanduser()

        appdir = Path(inspect.stack()[-1][1]).parent
        self.eekdir = Path(self.ookdir/"Eeks")

        # Assumed to exist:
        self.ookeekdir = appdir/"eeks"

        self.dbdirpath = Path(dbdirpath).resolve()

    def initialiseApp(self):
        '''
        Initialise the structures to hold ook application preferences and caches
        '''

        if not self.ookdir.exists():
            self.ookdir.mkdir(parents=True)
        if not self.eekdir.exists():
            self.eekdir.mkdir(parents=True)

    @property
    def dbpath(self):
        return self.dbdirpath/"graph.db"
    @property
    def filesdir(self):
        return self.dbdirpath/"Files"
    @property
    def cachedir(self):
        return self.dbdirpath/"Cache"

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
class Eeks(type):
    '''
    Add the parameter metaclass = Eek in any class to make it a plugin
    '''


    def __init__(cls, name, bases, attrs):
        if not hasattr(cls, 'eeks'):
            # Called when the metaclass is first instantiated
            cls.eeks = []
        else:
            # Called when a plugin class is imported
            cls.eeks.append(cls())

    def getEeks(eektype=None):

        matchingeeks = []
        for eek in Eek.eeks:
            if eektype is None or (eek.type == eektype):
                matchingeeks.append(eek)


        ## plugins get executed in alphabetical order, first by filename then by internal class
        matchingeeks.sort(key=lambda x: x.priority, reverse=True)

        return matchingeeks

# --------------------------------------------------------------------------
class Eek(object, metaclass=Eeks):

    type = "Default"
    priority = 1

# --------------------------------------------------------------------------
def collectEeks(basename, basepath):

    # TODO use config to find eeks

    p = Path(basepath).expanduser()
    files = p.glob('**/*.py')
    for f in files:
        name = '.'.join( [basename]+ list(f.relative_to(p).parent.parts) )
        spec = importlib.util.spec_from_file_location(name, f.as_posix())
        foo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(foo)


# TODO write eek summary logging that gives what is loaded and the order

# --------------------------------------------------------------------------
# Low level
def addFile(source, graph, config):
    '''
    Add file and File node to database.
    Include some basic metadata.
    Return link to File node
    If file already exists in DB just return link to node
    '''

    # By default treat paths as type Path
    if not isinstance(source, Path):
        source = Path(source)

    # if source is not a file skip the process
    if not os.path.isfile(source.as_posix()):
        logging.warning("Ignoring non-file object: %s", source)
        return None

    filehash = hashFile(source.as_posix())

    # check to see if file already in DB
    filenode = graph.fetch('(n:File)', WHERE='n.data.blake2b = :hash', hash=filehash).one
    if filenode is not None:
        logging.warning("File '%s' already in DB as %s", source, filehash)
        return filenode

    filenode = graph.Node('File', blake2b=filehash)

    stat = source.stat()
    filenode['size'] = stat.st_size
    filenode['ctime'] = stat.st_ctime

    mime = mimetypes.guess_type(source.as_posix())
    filenode['mime_type'] = mime[0]
   

    ext = source.suffix.lower()
    uid = filenode['uid']
    targetdir = config.filesdir/uid[:2]
    targetrelativepath = "%s/%s%s" % (uid[:2],uid, ext)
    target = config.filesdir / targetrelativepath
    filenode['path'] = targetrelativepath

    # get the number of pages if pdf
    if ext == '.pdf':
        try:
            out = subprocess.run(["pdfinfo", source.as_posix()], capture_output=True, check=True, universal_newlines=True)
            so=re.search('^\s*Pages:\s*(\d+)\s*$', out.stdout, re.MULTILINE)
            if so:
                filenode['pages'] = int(so.group(1))
        except:
            pass

    if targetdir.exists():
        logging.error("Directory '%s' already exists! Skipping adding '%s'", targetdir.as_posix(), source.as_posix())
        return None
    targetdir.mkdir()


    shutil.copyfile(source, target)
    filenode.save()

    return filenode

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

    # for debugging ...
    config = Config('../sample50.ook')
    g = graphydb.Graph(config.dbpath.as_posix())

    addFile("../alexandria.ook/Files/GE/GELWL03A6V7BIWL5DMSJ2ET5Y.pdf", g, config)
