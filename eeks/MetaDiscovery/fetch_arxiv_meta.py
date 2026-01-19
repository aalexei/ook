from ook_core.eek import Eek
import logging
import urllib.request, urllib.parse
import xml.etree.ElementTree as etree
import re

class fetchArxivMeta(Eek):
    type = "Meta Discovery"
    priority = 1.2
    
    def run(self, item):

        try:
            assert item['source']['name'].lower() == 'arxiv'
        except:
            return {}

        preid = int(item['preprintid'][:4])
        if preid < 704 or preid > 9100:
            # old style id, requires a main class 1991-08 -- 2007-04

            if 'preprintclass' in item:
                query = {
                    'id_list':'{preprintclass}/{preprintid}'.format(**item),
                    'start':0,
                    'max_results':1,
                }
            else:
                # try our luck with just the id
                query = {
                    'search_query':item['preprintid'],
                    'start':0,
                    'max_results':1,
                }
        else:
            # new style id no class required
            query = {
                'id_list':'{preprintid}'.format(**item),
                'start':0,
                'max_results':1,
            }

        url = 'http://export.arxiv.org/api/query?'+urllib.parse.urlencode(query)
        logging.info('Fetching arXiv metadata from %s', url)
        response = urllib.request.urlopen(url)
        r = response.read()
        root = etree.fromstring(r)

        entry = root.find('{http://www.w3.org/2005/Atom}entry')
        if entry is not None:

            out = {}
            out['title'] = entry.find('{http://www.w3.org/2005/Atom}title').text.strip()
            out['abstract'] = entry.find('{http://www.w3.org/2005/Atom}summary').text.strip()
            out['url'] = entry.find('{http://www.w3.org/2005/Atom}id').text.strip()


            D = entry.find('{http://www.w3.org/2005/Atom}published').text.strip()
            so = re.search(r'(?P<year>\d{4})\-(?P<month>\d{2})\-(?P<day>\d{2})', D)
            if so:
                out['date']=[int(so['year']), int(so['month']), int(so['day'])]

            authors = []
            for a in entry.findall('{http://www.w3.org/2005/Atom}author'):
                name = a.find('{http://www.w3.org/2005/Atom}name').text.strip()
                bits=name.split()
                # TODO prefix and suffix, Jr etc
                # TODO One name names - should end up in given
                family = bits[-1]
                given = []
                for n in bits[0:-1]:
                    n = re.sub(r'\.','', n)
                    given.append(n)
                d = {'given':given, 'family':family}

                authors.append(d)

            out['author'] = authors

            # Published?
            pub = {}
            jr = entry.find("{http://arxiv.org/schemas/atom}journal_ref")
            if jr is not None:
                pub['reference'] = jr.text

            doi = entry.find("{http://arxiv.org/schemas/atom}doi")
            if doi is not None:
                pub['doi'] = doi.text


            urls = []
            for link in entry.findall('{http://www.w3.org/2005/Atom}link'):
                u = link.get('href')
                if '/abs/' in u:
                    name='arXiv page'
                elif '/pdf/' in u:
                    name='pdf link'
                elif 'dx.doi.org' in u:
                    name='published doi'
                    pub['url'] = u
                else:
                    name='other'
                urls.append({'url':u, 'name':name})

            out['urls'] = urls

            if len(pub)>0:
                out['published'] = pub

            # TODO multiple classes?
            out['preprintclass'] = entry.find('{http://arxiv.org/schemas/atom}primary_category').get('term')

            comment = entry.find("{http://arxiv.org/schemas/atom}comment")
            if comment is not None:
                out['comment'] = comment.text


            # TODO Other fields:
            #
            # updated
            # schemas
           
            return out

        return {}    

