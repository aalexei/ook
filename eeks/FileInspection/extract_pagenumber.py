from ook_core.eek import Eek
import logging
import os, subprocess, re


class extractPdfPagenumberEek(Eek):
    type = "File Inspection"
    priority = 1.2

    def run(self, sourcepath, textpath):

        if sourcepath.suffix=='.pdf':
            out = subprocess.run(["pdfinfo", sourcepath.as_posix()], check=True, capture_output=True, text=True).stdout
            so=re.search('^\s*Pages:\s*(\d+)\s*$', out, re.MULTILINE)
            if so:
                return {'pages':int(so.group(1))}
        
        return {}
 
class extractDjvuPagenumberEek(Eek):
    type = "File Inspection"
    priority = 1.2

    def run(self, sourcepath, textpath):

        if sourcepath.suffix=='.djvu':
            out = subprocess.run(["djvused", "-e", "n", sourcepath.as_posix()], check=True, capture_output=True, text=True).stdout
            so=re.search('^\s*(\d+)\s*$', out, re.MULTILINE)
            if so:
                return {'pages':int(so.group(1))}

        return {}
