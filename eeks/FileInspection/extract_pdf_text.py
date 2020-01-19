from ook_core.eek import Eek
import logging
import os, subprocess


class extractPdfTextEek(Eek):
    '''
    Extract full text of PDF to a cache.
    '''
    type = "File Inspection"
    priority = 10.0
    
    def run(self, filenode, config):
        
        if filenode['mimetype']=='application/pdf':
            textpath = config.cachepath(filenode['uid'])/"fulltext.txt"
            pdfpath = config.fullpath(filenode['uid'])
        
            subprocess.call(["pdftotext", pdfpath.as_posix(), textpath.as_posix()])
                    
            if os.path.exists(textpath):
                logging.info("Extracted full text of %s", filenode['uid'])
                # store only the relative path
                return {'filetext':paths.relpath(textpath)}
            else:
                logging.warn("Unable to generate full text for %s", filenode['uid'])
                
        return {}        
        
