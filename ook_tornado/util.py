def formatReference(doc):
    if doc['type']=='preprint':
        page = doc.get('eprint','???')
        volume = doc.get('eprinttype','???')
    elif doc['type']=='article':
        page = doc.get('startpage','???')
        volume = doc.get('volume','???')
    else:
        volume = "???"
        page = "???"


    source = doc.outN('n.kind=="Source"').one
    if 'abbreviation' in source:
        journal = source['abbreviation']
    else:
        journal = source['title']

    year = doc.get('year','???')

    formatted = "<b>{}</b>, {} ({})".format(volume, page, year)
    ref = {'ref': formatted, 'name':journal, 'uid':source['uid']}

    return ref


graph_stylesheet=[
    {'selector': 'edge',
        'style': {'target-arrow-shape': 'triangle',
                'curve-style': 'bezier',
                'text-rotation':'autorotate',
                'label':'data(label)',
                'text-wrap':'wrap',
                'color':'gray',
                'font-size':4}},

    {'selector': 'node',
        'style': {'content': 'data(label)', 'font-size':3,
                'width':'40px',
                'text-wrap':'wrap', 'text-max-width':'30px',
                'text-halign':'center', 'text-valign':'center'}},

    {'selector': '.Document',
        'style': {'shape': 'rectangle',
                  'background-color':'#B6CEB6'}},

    {'selector': '.Group',
        'style': {'shape': 'oval',
                  'background-color':'#82A396'}},

    {'selector': '.Person',
        'style': {'shape': 'circle',
                  'background-color':'#708BA3'}},

    {'selector': '.Source',
        'style': {'shape': 'octagon',
                  'background-color':'#737492'}},

    {'selector': 'node:selected',
        'style': {'background-color':'#f0eaaf'}},

    {'selector': 'edge:selected',
        'style': {'line-color':'#f0eaaf',
                  'target-arrow-color': '#f0eaaf'}},
]

def defaultLabel(n):
    if n['kind']=='Document':
        label = n.get('title','???')
    elif n['kind']=='Person':
        label = n.get('family', '???')
    elif n['kind']=='Source':
        label = n.get('title', '???')
    elif n['kind']=='Group':
        label = n.get('name', '???')
    elif n['kind']=='File':
        label = n.get('mime_type', '???')
    else:
        label = '???'
    return label
