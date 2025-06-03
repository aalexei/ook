from ook_core.eek import Eek
from ook_core import ook
import logging
import urllib.parse, json

# Copied from ook so we can modify
def formatCrossrefRef(ref):
    '''
    format a reference returned by crossref reference list
    '''
    formats = {
        'key':'<span class="badge">{}</span>',
        'doi':' <a href="https://doi.org/{}">DOI</a>',
        'author':', {}',
        'article-title':', <i>{}</i>',
        'journal-title':', {}',
        'volume-title': ', {}',
        'volume':' <b>{}</b>',
        'first-page':', {}',
        'year':' ({})',
    }
    out = ''
    for k,f in formats.items():
        if k in ref:
            out += f.format(ref[k])
    others = []
    for k,v in ref.items():
        if k not in formats and k[0]!= '_':
            others.append( '{}:{}'.format(k,v) )
    if len(others)>0:
        out += ' <code>{{{}}}</code>'.format(', '.join(others))
    return out

class References(Eek):
    type = "Item Info"
    priority = 0.5
    title = "References"

    def run(self, item):

        G = item.graph
        refs  = item.get('references', [])

        frefs = []
        for ref in refs:
            doinode = None
            if 'doi' in ref:
                doinode = G.fetch('[n:Document]', WHERE='n.data.doi = :doi', doi=ref['doi']).one

            if doinode is not None:
                params = urllib.parse.quote_plus(json.dumps([{'uid': doinode['uid']}]))
                indicator = f'''<a href="/space/?uids={params}"><div class="badge badge-success badge-sm"></div></a>'''
            else:
                indicator = '<div class="badge badge-warning badge-sm"></div>'
            fref = formatCrossrefRef(ref)
            frefs.append(f'<tr class=""><td>{indicator} {fref}</td></tr>')

        response = f"<table class='table table-zebra table-xs'>{ ''.join(frefs) }</table>"

        return response
