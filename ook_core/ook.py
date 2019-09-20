from pathlib import Path
import re, ast

# Hard code this initially
db_path = Path("~/projects/ook/sample50.ook").expanduser()
files_path = db_path/"Files"

schemas = {
    'Document':{
        'kind':{'type':'string', 'allowed':['Document']}, # XXX limited
        'mtime':{'type':'float'},
        'ctime':{'type':'float'},
        'type':{'type':'string', 'required': True}, # XXX limited
        'year':{'type':'integer'},
        'address':{'type':'string'},
        'doi':{'type':'string'},
        'times_read':{'type':'integer'},
        'citekey':{'type':'string'},
        'publisher':{'type':'string'},
        'eprinttype':{'type':'string'},
        'volume':{'type':'string'},
        'eprint':{'type':'string'},
        'urls':{'type':'string'},
        'notes':{'type':'string'},
        'title':{'type':'string'},
        'abstract':{'type':'string'},
        'number':{'type':'string'},
        'rating':{'type':'integer', 'min':0, 'max':5}, # XXX check current range
        'startpage':{'type':'string'},
        'issn':{'type':'string'},
        'endpage':{'type':'string'},
        'uid':{'type':'string'},
        'papersuuid':{'type':'string'},
        'xxx_editor_string':{'type':'string'},
        'xxx_author_string':{'type':'string'},
    },
    'Person':{
        'given':{'type':'list', 'schema': {'type': 'string'} },
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'ctime':{'type':'string'},
        'family':{'type':'string'},
        'kind':{'type':'string'},
        'papersuuid':{'type':'string'},
    },
    'Source':{
        'abbreviation':{'type':'string'},
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'summary':{'type':'string'},
        'citekey_base':{'type':'string'},
        'ctime':{'type':'string'},
        'publisher':{'type':'string'},
        'place':{'type':'string'},
        'kind':{'type':'string'},
        'title':{'type':'string'},
        'papersuuid':{'type':'string'},
    },
    'Group':{
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'ctime':{'type':'string'},
        'name':{'type':'string'},
        'kind':{'type':'string'},
    },
    'File':{
        'size':{'type':'string'},
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'mime_type':{'type':'string'},
        'md5':{'type':'string'},
        'ctime':{'type':'string'},
        'path':{'type':'string'},
        'kind':{'type':'string'},
        'pages':{'type':'string'},
        'paperspath':{'type':'string'},
        'papersuuid':{'type':'string'},
    },
    'In':{
        : 'startuid':{'type':'string'},
: 'uid':{'type':'string'},
: 'mtime':{'type':'string'},
: 'ctime':{'type':'string'},
: 'kind':{'type':'string'},
: 'enduid':{'type':'string'},

    },
   'From':{
       : 'startuid':{'type':'string'},
: 'uid':{'type':'string'},
: 'mtime':{'type':'string'},
: 'ctime':{'type':'string'},
: 'kind':{'type':'string'},
: 'enduid':{'type':'string'},
   },
    'Author':{
        'startuid':{'type':'string'},
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'order':{'type':'string'},
        'ctime':{'type':'string'},
        'kind':{'type':'string'},
        'enduid':{'type':'string'},
    },
    'Editor':{
        'startuid':{'type':'string'},
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'order':{'type':'string'},
        'ctime':{'type':'string'},
        'kind':{'type':'string'},
        'enduid':{'type':'string'},
    },
    'Attached':{
        'startuid':{'type':'string'},
        'uid':{'type':'string'},
        'mtime':{'type':'string'},
        'order':{'type':'string'},
        'ctime':{'type':'string'},
        'kind':{'type':'string'},
        'enduid':{'type':'string'},
    }

}


# these fields do not show up as editable
skipfields=['uid','ctime','mtime', 'startuid', 'enduid']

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
        parsed[key] = value
    return parsed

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

