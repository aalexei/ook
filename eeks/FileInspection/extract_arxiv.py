from ook_core.eek import Eek
import logging
import os, subprocess, re


class identifyARXIVEek(Eek):
    type = "File Inspection"
    priority = 1.4

    
    def run(self, item, paths):
        
        if '_filetext' in item:
            # now we have the full text extract some identifiers
            
            # read only the beginning of the file
            fulltext = open(paths.fullpath(item['_filetext'])).read(8000)
            
            # Style 1 arxiv ID's
            so1 = re.search(r'^\s*arXiv:(?P<ref>.*/\d+).*\s+(?P<day>\d{1,2})\s+(?P<month>\w{3})\s+(?P<year>\d{4})\s*$', fulltext, re.MULTILINE)
            
            # Style 2 arxiv ID's
            so2 = re.search(r'^\s*arXiv:(?P<ref>\d{4}.\d{5}).*\s+(?P<day>\d{1,2})\s+(?P<month>\w{3})\s+(?P<year>\d{4})\s*$', fulltext, re.MULTILINE)
            
            if so1:
                ref = so1.group('ref')
                year = int(so1.group('year'))
                month = so1.group('month')
                logging.info("  Got ArXiv id: %s", ref)
                return {'arxiv':ref, 'year':year, 'month':month}
            elif so2:
                ref = so2.group('ref')
                year = int(so2.group('year'))
                month = so2.group('month')
                logging.info("Got ArXiv id: %s", ref)
                return {'arxiv':ref, 'year':year, 'month':month}
        
        return {}
 

