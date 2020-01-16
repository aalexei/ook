from ook_core.eek import Eek
import logging
import os, subprocess

class generateFileImageEek(Eek):
    type = "File Inspection"
    priority = 1.1

    
    def run(self, item, paths):
        
        if item['_filetype']=='pdf':
            imagepath = os.path.join(paths.cache(item['_filehash']), "page1.png")
            filepath = paths.fullpath(item['_filepath'])
                
            subprocess.call(["mudraw", "-o", imagepath, "-r", "60", "-g", filepath, "1"])
            
            if os.path.exists(imagepath):
                logging.info("Generated page 1 image of %s", item['_filehash'])
                return {'_fileimage':paths.relpath(imagepath)}
            else:
                logging.warn("Unable to generate image for %s", item['_filehash'])
                
        return {}
        
