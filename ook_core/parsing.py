#!/usr/bin/env python3

from pydantic import BaseModel, ValidationError, conint, conlist, validator
from typing import Literal, List
import re, ast
import time

# these schemas are mainly for editing checks
class NODEBASE(BaseModel):
    uid: str = None
    kind: Literal['Document','Person','Group','File','Source','Missing'] = None
    mtime: float = None
    ctime: float = None

    # internal
    ookdev: dict = None
    ui: dict = None

    class Config:
        extra = 'forbid'

class AffiliationDict(BaseModel):
    name: str = None
    location: str = None # not used?

    class Config:
        extra = 'forbid'

class NameDict(BaseModel):
    given: List[str] = None
    family: str = None
    prefix: str = None
    suffix: str = None

    # the orcid s sometimes supplied e.g. via crossref
    orcid: str = None

    # TODO is affiliation used?
    affiliation: List[AffiliationDict] = None

    class Config:
        extra = 'forbid'

class SourceDict(BaseModel):
    type: Literal['journal', 'institution', 'publisher', 'conference', 'archive'] =  None
    name: str = None
    location: str = None

    class Config:
        extra = 'forbid'

class UrlDict(BaseModel):
    url: str
    name: str = None

    class Config:
        extra = 'forbid'

class PublishedDict(BaseModel):
    reference: str = None
    doi: str = None
    url: str = None

    class Config:
        extra = 'forbid'

class Document(NODEBASE):

    # TODO move annotate to ui
    annotate: str = None
    rating: conint(ge=1, le=5) = None

    # TODO comment used?
    comment: str = None
    kind: str = 'Document'

    type: Literal['preprint', 'inproceedings', 'article', 'book', 'thesis', 'inbook',
                  'collection', 'unpublished', 'online', 'misc', 'unknown'] = 'unknown'

    # general
    source: SourceDict = None
    date: conlist(item_type=int, min_length=1, max_length=3) = None
    title: str = None
    author: List[NameDict] = None
    citekey: str = None
    citekeymanual: str = None

    # TODO move crossref to ookdev
    crossref: dict = None

    # TODO is citations used?
    citations: str = None

    # article
    doi: str = None
    issn: str = None
    volume: str = None
    issue: str = None

    # TODO combine url with urls (first in urls)
    urls: List[UrlDict] = None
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
    isbn: List[str] = None

    # inbook
    booktitle: str = None

    # preprint
    preprintid: str = None
    preprintclass: str = None
    preprintversion: int = None
    published: PublishedDict = None

    # thesis
    degree: str = None
    #institution: str = None

    # inproceedings
    # TODO better type for event
    event: dict = None

    # cache
    var_file: dict = None
    var_ref: dict = None

# TODO change var_ to cache_ ? or have a CACHE dict?
# TODO move crossref to ookdev?

class Person(NODEBASE):
    given: List[str]
    family: str
    orcid: str = None
    affiliation: List[AffiliationDict] = None

    # cache
    var_name: str = None
    var_doc_count: int = None

class Source(NODEBASE):
    type: Literal['journal', 'institution', 'publisher', 'conference', 'archive'] =  None
    abbreviation: str = None
    # TODO is summary used?
    summary: str = None

    # TODO move citekey_base into ook_dev
    citekey_base: str = None
    publisher: str = None
    location: str = None
    url: str = None
    name: str = None

    # cache
    var_doc_count: int = None

class Group(NODEBASE):
    name: str = None

    # TODO Move colors into ui
    fgcolor: str = None
    bgcolor: str = None
    description: str = None

    # cache
    var_doc_count: int = None

class File(NODEBASE):
    size: float = None
    mime_type: str = None
    blake2b: str = None
    ext: str = None
    path: str = None
    pages: int = None
    doi: str = None
    isbn: List[str] = None

    # TODO move ids into cache?
    preprintid: str = None
    preprintversion: int = None
    preprintclass: str = None
    preprintsource: str = None
    source: SourceDict = None
    role: str = None # e.g. "Suplemental"

    date: str = None

    # TODO move src_ into ookdev or cache
    src_preprint: str = None
    src_isbn: str = None

    # cache
    var_annotuid: str = None

# TODO preprint ect to VAR_preprint? i.e. it's cached info
# TODO src_preprint vs ookdev

class Missing(NODEBASE):
    reference: str = None
    citekey: str = None

    # cache
    var_cite_count: int = None

class User(NODEBASE):
    name: str
    email: str
    hashedpass: str
    theme: str = None

class Space(NODEBASE):
    name: str
    content: dict
    boxes: dict
    zoom: float = None
    pan: dict = None



class EDGEBASE(BaseModel):
    uid: str = None
    kind: Literal['In','Author','Editor',
                  'From','Attached','Cite',
                  'Annotated'] = None
    mtime: float = None
    ctime: float = None
    startuid: str = None
    enduid: str = None
    ookdev: dict = None
    ui: dict = None

    class Config:
        extra = 'forbid'

class In(EDGEBASE):
    pass

class From(EDGEBASE):
    pass

class Author(EDGEBASE):
    order: conint(ge=0) = None

class Editor(EDGEBASE):
    order: conint(ge=0) = None

class Attached(EDGEBASE):
    order: conint(ge=0) = None

class Cite(EDGEBASE):
    context: List[str] = None

class Annotated(EDGEBASE):
    pass

class Has(EDGEBASE):
    pass

SCHEMA = {
    'Document':Document,
    'Person':Person,
    'Source':Source,
    'Group':Group,
    'File':File,
    'Missing':Missing,
    'User':User,
    'Space':Space,
    'In':In,
    'From':From,
    'Author':Author,
    'Editor':Editor,
    'Attached':Attached,
    'Cite':Cite,
    'Annotated':Annotated,
    'Has':Has,
    }

# structural fields we don't want to make user editable
skipfields=['uid','ctime','mtime', 'startuid', 'enduid', 'annotate']

# long awkward fields that shouldn't appear in bulk edit
awkwardfields=['references', 'citations']

class EditValidateError(Exception):
    pass


def parse(text):
    '''
    Parse free-form text into fields and values
    '''
    fields={}
    pieces=re.split(r'(@@\S+)', text)

    while len(pieces)>0:
        p1 = pieces.pop(0)
        if not p1.startswith("@@"):
            continue
        key = p1[2:]
        value = pieces.pop(0).strip()

        # Skip evaluation for keys that should be strings but might be code
        if key not in ['startpage', 'endpage', 'number', 'volume', 'isbn', 'issn', 'preprintid', 'issue', 'articleid']:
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

    if 'isbn' in fields:
        fields['isbn'] = [f.strip() for f in fields['isbn'].split()]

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
        if key in skipfields or key in awkwardfields or key.startswith('var_'):
            continue
        if key=="isbn":
            # isbn is a list of strings just add then as space delimited strings
            out.append('@@isbn '+' '.join(value))
        elif isinstance(value, str) and '\n' in value:
            out.append('@@{}\n{}'.format(key, value))
        else:
            out.append('@@{} {}'.format(key, value))

    return '\n'.join(out)


def check_all_items(path):
    import sys
    sys.path.append('/Users/alexei/projects/ook/ook-git')
    from ook_core import ook

    g = ook.OokGraph(sys.argv[1])

    fails = 0
    items = g.fetch('(n)')
    for i,n in enumerate(items):
        try:
            SCHEMA[n['kind']](**n.data)
        except Exception as err:
            fails+=1
            if fails < 20:
                print("-"*100)
                print(f"http://localhost:8888/view/{n['uid']}")
                print(err)
                print(n.data)
                #break

    print("-"*100)
    print(f"examined {i+1}/{len(items)} nodes, {fails} failed")


    print("="*100)
    items = g.fetch('-(e)>')
    for i,n in enumerate(items):
        try:
            SCHEMA[n['kind']](**n.data)
        except Exception as err:
            fails+=1
            if fails < 20:
                print("-"*100)
                print(f"http://localhost:8888/view/{n['uid']}")
                print(err)
                print(n.data)
                #break

    print("-"*100)
    print(f"examined {i+1}/{len(items)} edges, {fails} failed")

if __name__ == "__main__":
    import sys
    sys.path.append('/Users/alexei/projects/ook/ook-git')
    from ook_core import ook
    check_all_items(sys.argv[1])

    sys.exit()
    g = ook.OokGraph(sys.argv[1])

    fails = 0
    items = g.fetch('(n)')
    for i,n in enumerate(items):
        try:
            # print(n.data)
            text = unparse(n)
            # print(text)
            data = parse(text)
            # print(data)
            # print()
        except Exception as err:
            fails+=1
            if fails < 10:
                print("-"*100)
                print(f"http://localhost:8888/view/{n['uid']}")
                print(err)
                print(n.data)
                break
