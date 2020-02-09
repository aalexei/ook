from ook_core.eek import Eek
import subprocess


class extractPdfTextEek(Eek):
    '''
    Extract full text of PDF using pdftotext
    '''
    type = "Extract Text"
    priority = 1.0
    
    def run(self, source, destination):
        
        if source.suffix == '.pdf':

            subprocess.call(["pdftotext", source.as_posix(), destination.as_posix()])
               
        return {}

class extractDjvuTextEek(Eek):
    '''
    Extract full text of DJVU using djvutxt
    '''
    type = "Extract Text"
    priority = 1.0

    def run(self, source, destination):

        if source.suffix in ['.djvu', '.djv']:

            subprocess.call(["djvutxt", source.as_posix(), destination.as_posix()])

        return {}
