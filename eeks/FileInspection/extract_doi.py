from ook_core.eek import Eek
import logging
import os, subprocess, re


class identifyDOIEek(Eek):
    type = "File Inspection"
    priority = 1.3

    
    def run(self, item, paths):
        
        if '_filetext' in item:
            # now we have the full text extract some identifiers
            
            # read only the beginning of the file
            fulltext = open(paths.fullpath(item['_filetext'])).read(8000)
            
            extractDOI = re.search('(?<=doi)/?:?\s?[0-9\.]{7}/\S*[0-9]', fulltext.lower().replace('&#338;','-'))
            if not extractDOI :
                extractDOI = re.search('(?<=doi).?10.1073/pnas\.\d+', fulltext.lower().replace('pnas','/pnas')) # PNAS fix
            if not extractDOI :
                extractDOI = re.search('10\.1083/jcb\.\d{9}', fulltext.lower()) # JCB fix
         
            if extractDOI :
                cleanDOI = extractDOI.group(0).replace(':','').replace(' ','')
                if re.search('^/', cleanDOI) :
                    cleanDOI = cleanDOI[1:]
        
                if re.search('^10.1096', cleanDOI) : # FABSE J fix
                    cleanDOI = cleanDOI[:20]
        
                if re.search('^10.1083', cleanDOI) : # JCB second fix
                    cleanDOI = cleanDOI[:21]
        
                if len(cleanDOI) > 40 :
                    cleanDOItemp = re.sub(r'\d\.\d', '000', cleanDOI)
                    reps = {'.':'A', '-':'0'}
                    cleanDOItemp = replace_all(cleanDOItemp[8:], reps)
                    digitStart = 0
                    for i in range(len(cleanDOItemp)) :
                        if cleanDOItemp[i].isdigit() :
                            digitStart = 1
                        if cleanDOItemp[i].isalpha() and digitStart :
                            break
                    
                    cleanDOI = cleanDOI[0:(8+i)]
                    
                cleanDOI = cleanDOI.strip()
                logging.info("Got DOI: %s", cleanDOI)
                return {'doi':cleanDOI}
            
        
        return {}
 

