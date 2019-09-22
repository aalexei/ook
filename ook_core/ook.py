from pathlib import Path
import sys, os, configparser
import importlib.util
import re, ast, inspect
import cerberus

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
    }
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


def get_author_list(n):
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

