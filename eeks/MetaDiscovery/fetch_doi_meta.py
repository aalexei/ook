from ook_core.eek import Eek
from ook_core.bibtex import parseBibTeXEntry
import logging
import urllib.request, urllib.parse
#import ook.bibtex
import logging

class fetchDOIMeta(Eek):
    type = "Meta Discovery"
    priority = 1.1
    

    def run(self, item):
        
        if 'doi' in item:
            
            #headers = {"accept": "application/vnd.citationstyles.csl+json"}
            #headers = {"accept": "application/citeproc+json"}
            headers = {"accept": "application/x-bibtex"}
            
            url = "http://doi.org/" + item['doi']
            
            logging.info('Fetching DOI metadata from %s', url)
            req = urllib.request.Request(url, None, headers)
            response = urllib.request.urlopen(req)
            r = response.read()
            
            # XXX checks for sanity of response?
            out = parseBibTeXEntry(r.decode(errors='ignore'))
        
            return out
        
        return {}
    
# TODO switch to json
