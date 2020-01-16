from ook_core.eek import Eek
import logging
import os, subprocess, re


class extractPdfPagenumberEek(Eek):
    type = "File Inspection"
    priority = 1.2

    def run(self, item, paths):
        
        if item['_filetype']=='pdf':
            filepath = paths.fullpath(item['_filepath'])
            out = subprocess.check_output(["pdfinfo", filepath], universal_newlines=True)
            so=re.search('^\s*Pages:\s*(\d+)\s*$', out, re.MULTILINE)
            if so:
                logging.info("Got number of pages from %s", item['_filehash'])
                return {'_filepages':int(so.group(1))}
        
        return {}
 

