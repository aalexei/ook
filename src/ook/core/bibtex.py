#!/usr/bin/env python

import re, sys, string, logging
from . import latexenc

## A rough grammar from http://tex.stackexchange.com/questions/16490/the-gold-standard-in-bibtex-databases/16492#16492
##
## Database  ::= (Junk '@' Entry)*
## Junk      ::= .*?
## Entry     ::= Record | Comment | String | Preamble
## Comment   ::= "comment" [^\n]* \n     -- ignored
## String    ::= "string" '{' Field* '}'
## Preamble  ::= "preamble" '{' .* '}'   -- (balanced)
## Record    ::= Type '{' Key ',' Field* '}'
##           |   Type '(' Key ',' Field* ')' -- not handled
## Type      ::= Name
## Key       ::= Name
## Field     ::= Name '=' Value
## Name      ::= [^\s\"#%'(){}]*
## Value ::= [0-9]+
##       |   '"' ([^'"']|\\'"')* '"'
##       |   '{' .* '}'          -- (balanced)

BIBTEXFIELDS = {
    'article':{
        'description':'An article from a journal or magazine.',
        'required': ['author', 'title', 'journal', 'year'],
        'optional': ['volume', 'number', 'pages', 'month', 'note']},
    'book':{
        'description':'A book with an explicit publisher.',
        "required": ['author', 'editor', 'title', 'publisher', 'year'],
        "optional": ['volume', 'number', 'series', 'address', 'edition', 'month', 'note']},
    'booklet':{
        'description':'A work that is printed and bound, but without a named publisher or sponsoring institution.',
        "required": ['title'],
        "optional": ['author', 'howpublished', 'address', 'month', 'year', 'note']},
    'inbook':{
        'description':'A part of a book, usually untitled. May be a chapter (or section, etc.) and/or a range of pages.',
        "required": ['author', 'editor', 'title', 'chapter', 'pages', 'publisher', 'year'],
        "optional": ['volume', 'number', 'series', 'type', 'address', 'edition', 'month', 'note']},
    'incollection':{
        'description':'A part of a book having its own title.',
        "required": ['author', 'title', 'booktitle', 'publisher', 'year'],
        "optional": ['editor', 'volume', 'number', 'series', 'type', 'chapter', 'pages', 'address', 'edition', 'month', 'note']},
    'inproceedings':{
        'description':'An article in a conference proceedings.',
        "required": ['author', 'title', 'booktitle', 'year'],
        "optional": ['editor', 'volume', 'number', 'series', 'pages', 'address', 'month', 'organization', 'publisher', 'note']},
    'manual':{
        'description':'Technical documentation.',
        "required": ['title'],
        "optional": ['author', 'organization', 'address', 'edition', 'month', 'year', 'note']},
    'mastersthesis':{
        'description':"A Master's thesis.",
        "required": ['author', 'title', 'school', 'year'],
        "optional": ['type', 'address', 'month', 'note']},
    'misc':{
        'description':'For use when nothing else fits. [Default]',
        "required": ['title'],  # modification from spec: BibTeX has 'title' as optional
        "optional": ['author', 'howpublished', 'month', 'year', 'note']},
    'phdthesis':{
        "required": ['author', 'title', 'school', 'year'],
        "optional": ['type', 'address', 'month', 'note']},
    'proceedings':{
        'description':'The proceedings of a conference.',
        "required": ['title', 'year'],
        "optional": ['editor', 'volume', 'number', 'series', 'address', 'month', 'publisher', 'organization', 'note']},
    'techreport':{
        'description':'A report published by a school or other institution, usually numbered within a series.',
        "required": ['author', 'title', 'institution', 'year'],
        "optional": ['type', 'number', 'address', 'month', 'note']},
    'unpublished':{
        'description':'A document having an author and title, but not formally published.',
        "required": ['author', 'title', 'note'],
        "optional": ['month', 'year']},
}

# fields begining with "_" should be considered non-editable (at least not by hand)

REQUIREDFIELDS = [ "_id", "title", "labels", "_modified", "_created", "class", "_revision"]

OPTIONALFIELDS = ["doi", "arxiv", "isbn", "notes", "rating", "bibkey", "abstract",
                  "_filesize", "_filehash", "_fileimage", "_filetext", "_filepages", "_filename"]

# also patches have _parent, _timestamp, _patch

CLASSFIELDS = [key for key in BIBTEXFIELDS]

# ------------------------------------------------------------------------------ 
def parseBibTeXEntry(text):
    '''
    Translate a bib entry into the database version of an Item
    '''
    
    # parse raw text into python dictionary of bib entry
    bib = bib2dict(text)
    
    # clean up and validate fields
    bib = cleanupFields(bib)
    
    return bib
    
# ------------------------------------------------------------------------------ 
def bib2dict(bib):
    '''
    Break apart a bibTeX entry into key-value pairs in a Python dict
    '''
    parsed = {}

    STATE="outside"
    DELIM=''
    key = []
    value = []
    for j,b in enumerate(bib):
        if STATE=="outside": 
            # outside entry
            if b=='@':
                STATE="class"
                
        elif STATE=="class":
            # parsing class
            if b == '{':
                parsed['class'] = (''.join(value)).strip().lower() # classes are lowercase
                value=[]
                STATE="bibkey"
            else:
                value.append(b)
                
        elif STATE=="bibkey":
            if b == ',' or b == '\n':
                parsed['bibkey'] = (''.join(value)).strip()
                value=[]
                STATE="key"
            else:
                value.append(b)
                
        elif STATE=="key":
            if b == "=":
                STATE="prevalue"
            else:
                key.append(b)
                
        elif STATE=="prevalue":
            # depth of {...} groups inside the value, e.g. title = {A {T}itle}
            depth = 0
            if b == "{":
                STATE = "value"
                DELIM = "}"
            if b == '"':
                STATE = "value"
                DELIM = '"'
            elif b in string.digits:
                value.append(b)
                STATE = "value"
                DELIM = ""
                
        elif STATE=="value":
            # braces nested in the value are part of it, not its end
            if b == '{':
                depth += 1
                value.append(b)
                continue
            if b == '}' and depth > 0:
                depth -= 1
                value.append(b)
                continue
            if depth > 0:
                value.append(b)
                continue
            # match end of value sequence:
            so1 = re.search(r'^(%s\s*,[ \t]*\n)'%DELIM,bib[j:])
            # final ',' can be skipped:
            so2 = re.search(r'^(%s\s*})'%DELIM,bib[j:])
            if so1:
                k=(''.join(key)).strip().lower() # keys are lowercase
                parsed[k] = (''.join(value)).strip()
                key = []
                value = []
                STATE="postvalue"
                SKIPTO = j + len(so1.group(1))-1
            elif so2:
                k=(''.join(key)).strip().lower()
                parsed[k] = (''.join(value)).strip()
                key = []
                value = []
                break
            else:
                value.append(b)
                
        elif STATE=='postvalue':
            if j == SKIPTO:
                STATE="key"
        
        
    return parsed

    
# ------------------------------------------------------------------------------ 
def cleanupFields(bib):
    '''
    clean up the fields of a parsed bib entry
    '''
    
    if bib['class'] not in CLASSFIELDS:
        logging.error("Unknown BibTeX item class '%s', changing to 'misc'", bib['class'])
        bib['class'] = 'misc'
        
    # clean up entries that tend to have embeded newlines
    # keep 2 or more newlines in a row, remove rest
    for key in ['title','abstract']:
        if key in bib:
            bib[key] = removenewlines(bib[key])   
            
    # remove empty keys
    for key, value in list(bib.items()):
        if len(value)==0:
            del bib[key]    
            
    # this routine is also used to parse user-edited bibtex version
    # so allow editing of ook attributes and adding new ones
    # keys stating with "_" should not be edited though
    for key in list(bib.keys()):
        if key[0]=="_":
            logging.warn("Key '%s' is not allowed via BibTex, deleting.", key)
            del bib[key]
            
    # translate latex to unicode
    bib=latexenc.convert_to_unicode(bib)
            
    # split up names
    bib = splitNames(bib)
    
    bib = setBibkey(bib)
            
    return bib

# ------------------------------------------------------------------------------ 
def removenewlines(text):
    '''
    remove single linebreaks and collapse surrounding whitepace
    double or more linebreaks whithin whitespace are preserved
    '''
    lines = text.splitlines()
    text = ''
    for line in lines:
        line=line.strip()
        if len(line)==0:
            text += '\n'
        else:
            text += line + ' '
    if len(text)>0 and text[-1] == ' ': 
        text = text[:-1]

    return text

# ------------------------------------------------------------------------------ 
def splitNames(bib):
    '''
    Put name field in standard form: "[{'family':<...>, 'given':<...>}, ...]"
    '''
    
    for key in ['author', 'editor']:
        if key in bib:
            names = [a.strip() for a in bib[key].split(' and ')]
            names2 = []
            for a in names:
                if ',' in a:
                    family, given = [t.strip() for t in a.split(',', 1)]
                    given = [t.strip(' .') for t in given.split()]
                else:
                    apieces = [t.strip(' .') for t in a.split()]
                    family = apieces[-1]
                    #given = ' '.join(apieces[:-1])
                    given = apieces[:-1]
                names2.append({'family':family, 'given':given})
                
            bib[key] = names2
    
    return bib

# ------------------------------------------------------------------------------ 
def setBibkey(bib):

    try:
        if bib['class'] == 'article':
            year = str(bib['year'])[2:]
            
            author = bib['author'][0]['family'].lower()
            
            pages = bib['pages'].split('--')[0]
            
            bib['bibkey'] = year+author+pages
    except:
        # ignore all errors
        pass
    
    return bib
    


# ------------------------------------------------------------------------------ 
def parseBibTeXFile(filepath):
    
    fp = open(filepath, encoding="latin-1")
    text = fp.read()
    fp.close()
    
    out = []
    
    tmp = text.split('@')

    bibs = ["@"+bib for bib in tmp[1:]]
    
    for bib in bibs:
        print(bib)
        if re.search('^@comment', bib, re.I):
            print("skipping comment")
        else:
            parsed =  parseBibTeXEntry(bib)
            print(parsed)
            out.append(parsed)
        print("-"*80)

    
    return out


# ------------------------------------------------------------------------------
# N.B. Arxiv seems to use @misc if unpublished otherwise @article.
typemap = {
    'book':'BOOK',
    'article':'ARTICLE',
    'preprint':'MISC',
}

def toBibEntry(entry):
    '''
    Convert a single entry to bibtex. Only use data in item itself.
    '''

    out = ['@',typemap.get(entry['type'],'MISC'),'{',entry.get('citekey',''),',\n']

    out.append('\t year = {{{}}},\n'.format(entry.get('date',[0])[0]))
    out.append('\t title = {{{}}},\n'.format(entry.get('title','')))

    for role in ['author','editor']:
        if role in entry:
            authors = []
            for a in entry[role]:
                authors.append('{} {}'.format(' '.join(a.get('given',[])), a.get('family','')))
            out.append('\t {} = {{{}}},\n'.format(role,' and '.join(authors)))

    ntype = entry.get('type','')
    if ntype == 'article':
        out.append('\t journal = {{{}}},\n'.format(entry.get('source',{'name':''})['name']))
        if 'articleid' in entry:
            out.append('\t pages = {{{}}},\n'.format(entry['articleid']))
        elif 'startpage' in entry:
            out.append('\t pages = {{{}}},\n'.format(entry['startpage']))

        if 'volume' in entry:
            out.append('\t volume = {{{}}},\n'.format(entry['volume']))

    if ntype == 'preprint':
        out.append('\t archivePrefix = {{{}}},\n'.format(entry.get('source',{'name':''})['name']))

        out.append('\t eprint = {{{}}},\n'.format(entry.get('preprintid','')))

        if 'preprintclass' in entry:
            out.append('\t primaryClass = {{{}}},\n'.format(entry.get('preprintclass','')))

    if ntype == 'book':
        if 'source' in entry:
            out.append('\t publisher = {{{}}},\n'.format(entry['source'].get('name','')))



    out.append('}')

    return ''.join(out)


def toBibTex(entries):
    '''
    Convert entries to bibtex
    '''

    out = []
    for entry in entries:
        out.append(toBibEntry(entry))

    return ',\n\n'.join(out)

# ===============================================================================
if __name__ == "__main__":
    
    bibs = parseBibTeXFile(sys.argv[1])
