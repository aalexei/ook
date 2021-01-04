#!/usr/bin/env python3

# python 3.7 retains dictionary order
def format_ref(ref):
    formats = {
        'key':'[<var>{}</var>]',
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
