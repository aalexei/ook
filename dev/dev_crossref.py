#!/usr/bin/env python3

import json


def copyExistingKeys(keys, source, target):
    '''
    Copy keys from source to target if present in source
    '''
    for k in keys:
        if k in source:
            target[k] = source[k]


def copyKey(source, sk, target, tk=None):
    if sk in source:
        if tk is None:
            tk=sk
        target[tk] = source[sk]

def run(item):
    if 'doi' in item:
        headers = {"accept": "application/vnd.citationstyles.csl+json"}

        url = "http://doi.org/" + item['doi']

        logging.info('Fetching DOI metadata from %s', url)
        req = urllib.request.Request(url, None, headers)
        response = urllib.request.urlopen(req)
        r = json.loads(response.read())

        myprint(r)
        data = {}

        if r['type'] in ['book','monograph']:
            data['type'] = 'book'

        elif r['type'] in ['article','article-journal','article-magazine']:
            data['type'] = 'article'
            copyKey(r,'article-number',data,'articleid')
            copyKey(r,'issue',data)

            jname = r['container-title']
            jshort = r['container-title-short']
            data['_journal'] = {'name':jname, 'short':jshort}

        elif r['type'] in ['thesis']:
            data['type'] = 'thesis'

        # common keys with straight forward equivalents
        copyKey(r,'title',data)
        copyKey(r,'abstract',data)
        copyKey(r,'DOI',data,'doi')
        copyKey(r,'ISBN',data,'isbn')
        copyKey(r,'URL',data,'url')
        copyKey(r,'volume',data)

        copyKey(r,'publisher',data)
        copyKey(r,'publisher-location',data,'location')

        if 'author' in r:
            authors = []
            for aj in r['author']:
                a = {}
                copyKey(aj, 'family', a)
                copyKey(aj, 'suffix', a)
                if 'given' in aj:
                    a['given'] = [n.strip(' .').capitalize() for n in aj['given'].split()]
                authors.append(a)
            if len(authors)>0:
                data['author'] = authors

        if 'issued' in r and 'date-parts' in r['issued']:
            dp = r['issued']['date-parts'][0]
            data['year'] = dp[0]
            if len(dp) > 1:
                data['month'] = dp[1]
            if len(dp) > 2:
                data['day'] = dp[2]

        if 'link' in r:
            urls = []
            for link in r['link']:
                u = {}
                copyKey(link,'URL',u,'url')
                copyKey(link,'intended-application',u,'name')
                urls.append(u)
            data['urls'] = urls

        if 'page' in r:
            pp = r['page'].split('-')
            if len(pp)>0:
                data['startpage'] = pp[0]
            if len(pp)>1:
                data['endpage'] = pp[1]

        # cross-ref also returns references with doi's!
        # let's keep a copy under references
        copyKey(r, 'reference', data, 'references')

        return(data)

# ===============================================================================
if __name__ == "__main__":
    pass
