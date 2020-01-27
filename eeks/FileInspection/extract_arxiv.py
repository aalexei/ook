from ook_core.eek import Eek
import os, subprocess, re


class identifyARXIVEek(Eek):
    type = "File Inspection"
    priority = 1.4

    
    def run(self, sourcepath, textpath):

        if textpath.exists():

            # read only the beginning of the file
            with textpath.open() as fp:
                fulltext = fp.read(8000)
            
            # Style 1 arxiv ID's
            so1 = re.search(r'^\s*arXiv:(?P<ref>.*/\d+).*\s+(?P<day>\d{1,2})\s+(?P<month>\w{3})\s+(?P<year>\d{4})\s*$', fulltext, re.MULTILINE)
            
            # Style 2 arxiv ID's
            so2 = re.search(r'^\s*arXiv:(?P<ref>\d{4}.\d{5}).*\s+(?P<day>\d{1,2})\s+(?P<month>\w{3})\s+(?P<year>\d{4})\s*$', fulltext, re.MULTILINE)
            
            if so1:
                ref = so1.group('ref')
                year = int(so1.group('year'))
                month = so1.group('month')
                return {'arxiv':ref, 'year':year, 'month':month}
            elif so2:
                ref = so2.group('ref')
                year = int(so2.group('year'))
                month = so2.group('month')
                return {'arxiv':ref, 'year':year, 'month':month}
        
        return {}
 

