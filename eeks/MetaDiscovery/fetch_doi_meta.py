from ook_core.eek import Eek
from ook_core.bibtex import parseBibTeXEntry
import logging
import re
import urllib.request, urllib.parse
#import ook.bibtex
from crossref_commons import retrieval

def copyKey(source, sk, target, tk=None, convert=None):
    '''
    Copy item from source to target if it exists
    Changing target key if tk defined
    Pass target value through convert function if given
    '''
    if sk in source:
        if tk is None:
            tk=sk
        if convert is None:
            target[tk] = source[sk]
        else:
            target[tk] = convert(source[sk])

def firstIfList(item):
    '''
    If item is a list return first entry, otherwise return item
    '''
    if isinstance(item, list):
        return item[0]
    else:
        return item

def flatten(item):
    '''
    If item is a list return string of joined items, otherwise return item
    '''
    if isinstance(item,list):
        return '; '.join(item)
    else:
        return item

def convertDate(item):
    '''
    Dates in cross ref represented as {'date-parts': [[2018, 5, 30]], 'date-time': '2018-05-30T02:43:27Z', 'timestamp': 1527648207000}
    Convert to variable length list of ints: [year,month,day] e.g. [2018, 5, 30]
    The timestamps don;t seem to convert properly
    '''
    if 'date-parts' in item:
        return item['date-parts'][0]
    else:
        raise Exception("Couldn't convert date")



def crossref2ook(r):
    '''
    Convert crossref results too ook bibliographic data
    See https://github.com/Crossref/rest-api-doc/blob/master/api_format.md
    '''
    data = {}

    # 'date' field will get overidden below for some types e.g. thesis
    copyKey(r,'issued',data,'date', convertDate)

    # Keep some crossref info
    cr = {}
    copyKey(r, 'type', cr)
    copyKey(r, 'deposited', cr, convert=convertDate)
    copyKey(r, 'references-count', cr, 'refs-out')
    copyKey(r, 'is-referenced-by-count', cr, 'refs-in')
    data['crossref'] = cr

    T=r['type']
    if T in ['book','monograph','reference-book','edited-book']:
        data['type'] = 'book'

    elif T in ['journal-article']:
        data['type'] = 'article'
        copyKey(r,'article-number',data,'articleid')
        copyKey(r,'issue', data)

        # the journal is contained in 'container' fields
        J = {'type':'journal'}
        if 'container-title' in r:
            J['name'] = firstIfList(r['container-title'])
        if 'container-title-short' in r:
            J['short'] = firstIfList(r['container-title-short'])
        if len(J)>0:
            data['source'] = J

    elif T in ["book-track","book-part","book-section","book-chapter"]:
        data['type'] = 'inbook'

    elif T in ['thesis', 'dissertation']:
        data['type'] = 'thesis'
        copyKey(r, 'degree', data, convert=firstIfList)
        copyKey(r,'approved', data, 'date', convert=convertDate)
        if 'institution' in r:
            ins={'type':'institution'}
            for k,v in r['institution'].items():
                ins[k] = flatten(v)
            data['source'] = ins

    elif T in ["book-series", "standard-series", "report-series", "journal-issue",
               "journal", "book-set", "journal-volume", "proceedings-series", "proceedings"]:
        data['type'] = 'collection'
        # TODO differentiate more?

    elif T in ["proceedings-article"]:
        data['type'] = 'inproceedings'

        # will make the publisher the official source
        # but keep the event data in item
        if 'event' in r:
            ev = {'type':'conference'}
            for k,v in r['event'].items():
                if k in ['start','end']:
                    ev[k] = convertDate(v)
                else:
                    ev[k]=v
            data['event'] = ev
            # TODO the source is the event or the publisher? check data.

        copyKey(r, 'container-title', data, 'booktitle',convert=firstIfList)

    elif T in ["report"]:
        data['type'] = 'unpublished'

    elif T in ["posted-content"]:
        data['type'] = 'online'

    else:
        data['type'] = 'misc'

    # common keys with straight forward equivalents
    copyKey(r,'title',data, convert=firstIfList)
    copyKey(r,'abstract',data)
    copyKey(r,'DOI',data,'doi')
    copyKey(r,'ISSN',data,'issn',convert=firstIfList)

    # NB ISBN should always return a list according to spec
    copyKey(r,'ISBN',data,'isbn')
    if 'isbn' in data and not isinstance(data['isbn'],list):
        data['isbn'] = [data['isbn']]

    copyKey(r,'URL',data,'url')
    copyKey(r,'volume',data)

    # if no source has been set above use publisher if available
    if 'source' not in data:
        # for articles keep journal info not publisher
        if 'publisher' in r:
            pub={'type':'publisher'}
            copyKey(r,'publisher',pub,'name')
            copyKey(r,'publisher-location',pub,'location')
        data['source'] = pub

    # Massage the authors to ook format
    for role in ['author', 'editor']:
        if role in r:
            people = []
            for araw in r[role]:
                a = {}
                copyKey(araw, 'family', a)
                if 'affiliation' in araw and len(araw['affiliation'])>0:
                    a['affiliation'] = araw['affiliation']
                copyKey(araw, 'ORCID', a, 'orcid')
                if 'given' in araw:
                    bits = re.split(r'[\s\.]+',araw['given'])
                    given = []
                    for b in bits:
                        b = b.strip(' .').capitalize()
                        if len(b)>0:
                            given.append(b)
                    a['given'] = given
                people.append(a)
            if len(people)>0:
                data[role] = people


    if 'link' in r:
        urls = []
        for link in r['link']:
            u = {}
            copyKey(link,'URL',u,'url')
            copyKey(link,'intended-application',u,'name')
            urls.append(u)
        data['urls'] = urls

    # Seems to be <number> or <number>-<number> for range
    if 'page' in r:
        pp = r['page'].split('-')
        if len(pp)>0:
            data['startpage'] = pp[0]
        if len(pp)>1:
            data['endpage'] = pp[1]

    # cross-ref also returns references with doi's!
    # let's keep a copy under references
    if 'reference' in r:
        refs = []
        for ref in r['reference']:
            # copy across all keys but lowercase keys like 'DOI' to be consistent
            refs.append({k.lower():v for k,v in ref.items()})
        data['references'] = refs

    return(data)

class fetchDOIMeta(Eek):
    type = "Meta Discovery"
    priority = 1.1
    
    def run(self, item):

        data = {}

        if 'doi' in item:
            logging.debug("Fetching DOI %s", item['doi'])
            r=retrieval.get_publication_as_json(item['doi'])

            data = crossref2ook(r)

        return data
