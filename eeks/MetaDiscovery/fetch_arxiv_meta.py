from ook_core.eek import Eek
import logging
import urllib.request, urllib.parse
import xml.etree.ElementTree as etree

class fetchArxivMeta(Eek):
    type = "Meta Discovery"
    priority = 1.2
    
    def run(self, item):
        
        if 'arxiv' in item:

            query = {
                'search_query':item['arxiv'],
                'start':0,
                'max_results':1,
            }
            
            url = 'http://export.arxiv.org/api/query?'+urllib.parse.urlencode(query)
            
            logging.info('Fetching arXiv metadata from %s', url)
            response = urllib.request.urlopen(url)
            r = response.read()
            root = etree.fromstring(r)    
            
            results = int(root.find('{http://a9.com/-/spec/opensearch/1.1/}totalResults').text)
            if results == 0:
                return {}
            
            entry = root.find('{http://www.w3.org/2005/Atom}entry')
            out = {}
            out['title'] = entry.find('{http://www.w3.org/2005/Atom}title').text.strip()
            out['abstract'] = entry.find('{http://www.w3.org/2005/Atom}summary').text.strip()
            out['url'] = entry.find('{http://www.w3.org/2005/Atom}id').text.strip()
            authors = []
            for a in entry.findall('{http://www.w3.org/2005/Atom}author'):
                name = a.find('{http://www.w3.org/2005/Atom}name').text.strip()
                bits=name.split()
                family = bits[-1]
                given = bits[0]
                d = {'given':given, 'family':family}
                if len(bits)>2:
                    d['middle'] = " ".join(bits[1:-1])
                
                authors.append(d)
            
            out['author'] = authors
            
            # XXX Other fields:
            #
            # published
            # updated
            # comment
            # journal_ref
            # links  abs/pdf
            # schemas
            
            return out

        return {}    

