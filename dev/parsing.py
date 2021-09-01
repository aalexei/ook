#!/usr/bin/env python3

from pydantic import BaseModel, ValidationError, conint, conlist, validator
from typing import Literal, List
import re, ast
import time

# these schemas are mainly for editing checks
class NODEBASE(BaseModel):
    uid: str = None
    kind: Literal['Document','Person','Group','File','Source'] = None
    mtime: float = None
    ctime: float = None
    ookdev: dict = None

    class Config:
        extra = 'forbid'

class NameDict(BaseModel):
    given: List[str]
    family: str = None
    prefix: str = None
    suffix: str = None

    # the orcid s sometimes supplied e.g. via crossref
    # TODO should this really be part of the name spec?
    orcid: str = None

    class Config:
        extra = 'forbid'

class SourceDict(BaseModel):
    type: Literal['journal', 'institution', 'publisher', 'conference', 'archive'] =  None
    name: str = None

class Document(NODEBASE):
    # meta
    annotate: str = None
    rating: conint(ge=1, le=5) = None #{'type':'integer', 'min':1, 'max':5, 'coerce': int},
    comment: str = None
    kind: str = 'Document'

    type: Literal['preprint', 'inproceedings', 'article', 'book', 'thesis',
                  'collection', 'unpublished', 'online', 'misc', 'unknown'] = 'unknown'

    # general
    source: SourceDict = None
    date: conlist(item_type=int, min_items=1, max_items=3) = None
    title: str = None
    author: List[NameDict] = None
    citekey: str = None
    crossref: dict = None
    citations: str = None

    # article
    doi: str = None
    issn: str = None
    volume: str = None
    issue: str = None
    urls: List[dict] = None
    url: str = None
    notes: str = None
    startpage: str = None
    endpage: str = None
    articleid: str = None
    abstract: str = None
    number: str = None
    references: List[dict] = None

    # book
    publisher: str = None
    editor: List[NameDict] = None
    location: str = None
    edition: str = None
    isbn: str = None

    # preprint
    preprintid: str = None
    preprintclass: str = None
    preprintversion: int = None
    published: dict = None

    # thesis
    degree: str = None
    institution: str = None


class Person(NODEBASE):
    given: List[str]
    family: str
    papersuuid: str = None # temporary
    orcid: str = None

class Source(NODEBASE):
    type: Literal['journal', 'institution', 'publisher', 'conference', 'archive'] =  None
    abbreviation: str = None
    summary: str = None
    citekey_base: str = None
    publisher: str = None
    place: str = None
    url: str = None
    name: str = None
    papersuuid: str = None # temporary

class Group(NODEBASE):
    name: str = None
    fgcolor: str = None
    bgcolor: str = None

class File(NODEBASE):
    size: float = None
    mime_type: str = None
    md5: str = None
    path: str = None
    pages: int = None
    doi: str = None
    isbn: str = None
    preprintid: str = None
    preprintclass: str = None
    preprintsource: str = None
    paperspath: str = None # temporary
    papersuuid: str = None # temporary
    role: str = None

class Missing(NODEBASE):
    reference: str = None
    citekey: str = None

class EDGEBASE(BaseModel):
    uid: str = None
    kind: Literal['In','Author','Editor','From','Attached'] = None
    mtime: float = None
    ctime: float = None
    ookdev: dict = None
    startuid: str = None
    enduid: str = None

    class Config:
        extra = 'forbid'

class In(EDGEBASE):
    pass

class From(EDGEBASE):
    pass

class Author(EDGEBASE):
    order: conint(ge=1) = None

class Editor(EDGEBASE):
    order: conint(ge=1) = None

class Attached(EDGEBASE):
    order: conint(ge=1) = None

class Cite(EDGEBASE):
    context: List[str] = None

SCHEMA = {
    'Document':Document,
    'Person':Person,
    'Source':Source,
    'Group':Group,
    'File':File,
    'Missing':Missing,
    'In':In,
    'From':From,
    'Author':Author,
    'Editor':Editor,
    'Attached':Attached,
    'Cite':Cite,
    }

skipfields=['uid','ctime','mtime', 'startuid', 'enduid']

class EditValidateError(Exception):
    pass

def parse(text):
    '''
    Parse free form text into fiedls and values
    '''
    fields={}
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

        fields[key]=value

    if 'kind' not in fields:
        raise EditValidateError('kind\n  field "kind" must be present')
    kind = fields['kind']

    for k in ['author','editor']:
        if k in fields:
            name_field = fields[k]
            if not isinstance(name_field, list):
                # this will fail validation see if just list
                names = []
                for name in re.split(r';|\band\b',name_field):
                    # TODO prefix and suffix, Jr etc
                    # TODO One name names - should end up in given
                    if ',' in name:
                        f,r = name.split(',')
                        family = f.strip()
                        given_tmp = r.split()
                    else:
                        bits=name.strip().split()
                        family = bits[-1].strip()
                        given_tmp = bits[0:-1]
                    given = []
                    for n in given_tmp:
                        n = re.sub(r'\.','', n)
                        given.append(n)
                    d = {'given':given, 'family':family}
                    names.append(d)
                fields[k] = names

    if kind in SCHEMA:
        parsed = SCHEMA[kind](**fields)
    else:
        raise EditValidateError('kind\n  value of kind "{}" not recognised'.format(kind))

    return parsed.dict(exclude_none=True)

def unparse(data):
    out=[]
    for key,value in data.items():
        if key in skipfields or key.startswith('var_'):
            continue
        if isinstance(value, str) and '\n' in value:
            out.append('@@{}\n{}'.format(key, value))
        else:
            out.append('@@{} {}'.format(key, value))

    return '\n'.join(out)

if __name__ == "__main__":

    t='''
    @@kind Document
    @@type article
    @@doi 10.1186/s41235-017-0087-y
    @@date [2018, 1, 24]
    @@crossref {'type': 'journal-article', 'deposited': [2019, 10, 9], 'refs-out': 173, 'refs-in': 37}
    @@articleid 2
    @@issue 1
    @@source {'type': 'journal', 'name': 'Cognitive Research: Principles and Implications'}
    @@title Teaching the science of learning
    @@issn 2365-7464
    @@url http://dx.doi.org/10.1186/s41235-017-0087-y
    @@volume 3
    @@author [{'family': 'Weinstein', 'orcid': 'http://orcid.org/0000-0002-5144-968X', 'given': ['Yana']}, {'family': 'Madan', 'given': ['Christopher', 'R']}, {'family': 'Sumeracki', 'given': ['Megan', 'A']}]
    @@urls [{'url': 'http://link.springer.com/article/10.1186/s41235-017-0087-y/fulltext.html', 'name': 'text-mining'}, {'url': 'http://link.springer.com/content/pdf/10.1186/s41235-017-0087-y.pdf', 'name': 'text-mining'}, {'url': 'http://link.springer.com/content/pdf/10.1186/s41235-017-0087-y.pdf', 'name': 'similarity-checking'}]
    @@citekey 2018weinstein2
    '''

    tic0 = time.time()
    try:
        d = parse(t)
        print(d)
    except Exception as err:
        print(err)
    toc0 = time.time()
    print("overall:", toc0-tic0)

# TODO source vs publisher/institution etc vs _source
# TODO test against existing DBs
