from ook_core.eek import Eek
import logging
import os, subprocess


class extractPdfTextEek(Eek):
    type = "File Inspection"
    priority = 1.0
    
    def run(self, item, paths):
        
        if item['_filetype']=='pdf':
            textpath = os.path.join(paths.cache(item['_filehash']), "fulltext.txt" )
            filepath = paths.fullpath(item['_filepath'])
        
            subprocess.call(["pdftotext", filepath, textpath])
                    
            if os.path.exists(textpath):
                logging.info("Extracted full text of %s", item['_filehash'])
                # store only the relative path
                return {'_filetext':paths.relpath(textpath)}
            else:
                logging.warn("Unable to generate full text for %s", item['_filehash'])
                
        return {}        
        
