import dash_core_components as dcc
import dash_html_components as html
import dash_bootstrap_components as dbc
from dash.dependencies import Input, Output
import dash_cytoscape as cyto

from ook_core import ook
from ook_core.graphydb import Graph

from . import common
from .app import app


layout = [
    dbc.Row([
        dbc.Col(id='item-view-content'),
    ]),
]

#
# Generic
#
def formatGeneric(n):
    table = [html.Thead(html.Tr([html.Th('key'),html.Th('value')]))]
    body_content = []
    for key, value in n.items():
        body_content.append(html.Tr([
            html.Td(key), html.Td(repr(value))
        ]))
    table.append(html.Tbody(body_content))
    html_table = dbc.Table(table)
    return [
        html.H3(['Item {uid} ({kind})'.format(**n)]),
        html_table,
    ]


#
# Document
#
def formatDocument(n):
    html_title = html.H3(n.get('title',''))
    html_abstract = html.Blockquote(n.get('abstract',''))

    html_author_bits = [
        html.Span([html.A(a['full'], href='/view/{}'.format(a['uid'])),' ', dbc.Badge(a['count']), ' '])
        for a in ook.getAuthorList(n)
    ]
    html_authors = html.Span(html_author_bits)

    files = n.outN('n.kind=="File"', ORDER='e.data.order')
    if len(files)>0:
        path = '/file/'+files[0]['path']
    else:
        path = ''
    html_file = html.A(['📖 File'], href=path, target="_blank")

    # groups
    groups = n.graph.fetch('(n:Group)')
    options = [{'label':g['name'], 'value':g['name']} for g in groups]
    current = [g['name'] for g in n.outN('n.data.kind="Group"')]

    # graph
    elements = [{'data':{'id':n['uid'], 'label':n['title']}, 'classes':n['kind']}]
    edges = n.outE()
    for edge in edges:
        item = edge.end
        elements.append({'data':{'id':item['uid'], 'label':common.defaultLabel(item)}, 'classes':item['kind']})
        if edge['kind'] in ['Author', 'File']:
            label = "{kind}\n\n {order}".format(**edge)
        else:
            label = "{kind}\n\n \u200b".format(**edge)
        elements.append({'data':{'source':n['uid'], 'target':item['uid'], 'id':edge['uid'], 'label':label}})

    graph = cyto.Cytoscape(
        id='cytoscape-group',
        elements=elements,
        style={'width': '100%', 'height': '500px'},
        stylesheet = common.graph_stylesheet,
        boxSelectionEnabled = True,
        layout={
            'name': 'cose'
        }
    )


    return [
        html_title,
        html_authors,
        html.Div([common.formatReference(n)," ", html_file]),
        html_abstract,
        dbc.Form([
            dbc.FormGroup([
                dbc.Label("Citekey ", html_for='citekey-input'),
                dbc.Input(id='citekey-input',value=n.get('citekey',''), placeholder='Citekey...',),
            ]),
            dbc.FormGroup([
                dbc.Label("Groups ", html_for='group-input'),
                dcc.Dropdown(id='group-input', options=options, multi=True, value=current, clearable=False),
            ]),
            dbc.FormGroup([
                dbc.Label("Citations ", html_for='citations-input'),
                dbc.Textarea(id='citations-input', value=n.get('citations',''), placeholder='Citations...'),
            ]),
        ]),
        graph,
    ]


#
# Group
#
def formatGroup(n):
    html_title = html.H3(['Group: ', n.get('name','')])

    edges = n.inE()
    count = len(edges)

    html_info = html.Div(['Members: {}'.format(count)])

    elements = [{'data':{'id':n['uid'], 'label':n['name']}, 'classes':n['kind']}]
    for edge in edges:
        item = edge.start
        elements.append({'data':{'id':item['uid'], 'label':item['title']}, 'classes':item['kind']})
        elements.append({'data':{'target':n['uid'], 'source':item['uid'], 'id':edge['uid'], 'label':edge['kind']+'\n\n \u200b'}})

    graph = cyto.Cytoscape(
        id='cytoscape-group',
        elements=elements,
        style={'width': '100%', 'height': '500px'},
        stylesheet = common.graph_stylesheet,
        layout={
            'name': 'cose'
        }
    )

    return [
        html_title,
        html_info,
        graph,
    ]


#
# Assemble page
#
@app.callback(
    Output('item-view-content', 'children'),
    [Input('url', 'pathname')]
)
def updateNode(pathname):

    uid = pathname[len('/view/'):]

    n = app.g.getuid(uid)

    if n is None:
        out = html.Div('Item empty')

    elif n['kind']=='Document':
        out = formatDocument(n)

    elif n['kind']=='Group':
        out = formatGroup(n)

    else:
        out = formatGeneric(n)
    return out



