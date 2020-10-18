from ook_core.eek import Eek
import logging

class setCitekey(Eek):
    type = "Meta Discovery OFF"
    priority = 1.7
    
    # XXX make bibkey generation more general

    def run(self, item):
        out={}
        try:
            if item['class'] == 'article':
                year = str(item['year'])[2:]
                author = item['author'][0]['family'].lower()
                pages = item['pages'].split('--')[0]
                out['bibkey'] = year+author+pages
                
        except:
            # ignore all errors
            pass

        return out

