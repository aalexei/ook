from pathlib import Path
from math import ceil

import dash_core_components as dcc
import dash_html_components as html
import dash_bootstrap_components as dbc
from dash.dependencies import Input, Output, State
import dash_daq as daq

from ook_core import ook
from ook_core.graphydb import Graph

from . import common
from .app import app

PAGE_SIZE = 15

layout = [
        dbc.Row([
        dbc.Col([
            dbc.Select(
                id="type-select",
                options=[
                    {"label": "Documents", "value": "D"},
                    {"label": "People", "value": "P"},
                    {"label": "Groups", "value": "G"},
                    {"label": "Sources", "value": "S"},
                    {"label": "Files", "value": "F", "disabled": True},
                ]),
        ], width=2),
        dbc.Col([
            dbc.Input(id='main-input', value='', placeholder='Search...', type='search', debounce=True),
        ]),
        dbc.Col([
            dbc.Select(
                id="sort-select",
                options=[
                    {"label": "Creation date ↑", "value": "CDR"},
                    {"label": "Creation date ↓", "value": "CD"},
                    {"label": "Publication date ↑", "value": "PDR"},
                    {"label": "Publication date ↓", "value": "PD"},
                ]),
        ],width=2),
    ],no_gutters=True),

    dbc.Row([
        dbc.Col([
            html.Span(['Page:',
            daq.NumericInput(id='current-page',value=1, min=1, max=1)]),
        ]),
    ]),

    dbc.Row([
        dbc.Col([
            dbc.ListGroup(id='result-list'),
        ]),
    ]),

]

def formatSource(n):

    title = n.get('title','???')

    paper_count = n.inE('e.kind="From"', COUNT=True)

    return dbc.ListGroupItem([
        dbc.ListGroupItemHeading([
            html.A(title, href="/view/{}".format(n['uid']), target="_blank"),
            ' ',
            dbc.Badge(paper_count, color="info", className="mr-1"),
                                 ]),
    ])

def formatGroup(n):

    title = n.get('name','???')

    paper_count = n.inE('e.kind="In"', COUNT=True)

    return dbc.ListGroupItem([
        dbc.ListGroupItemHeading([
            html.A(title, href="/view/{}".format(n['uid']), target="_blank"),
            ' ',
            dbc.Badge(paper_count, color="info", className="mr-1"),
                                 ]),
    ])

def formatPerson(n):

    given = ' '.join(n['given'])

    title = "{} {}".format(given, n['family'])

    paper_count = n.inE('e.kind="Author"', COUNT=True)

    return dbc.ListGroupItem([
        dbc.ListGroupItemHeading([
            html.A(title, href="/view/{}".format(n['uid']), target="_blank"),
            ' ',
            dbc.Badge(paper_count, color="info", className="mr-1"),
                                 ]),
    ])

def formatDocument(n):

    html_title = dbc.ListGroupItemHeading(html.A(n.get('title',''), href="/view/{}".format(n['uid']), target="_blank"))
    author_list = []
    ans = n.outN('e.kind=="Author"', ORDER='e.data.order')
    for an in ans:
        author_text = ' '.join(an['given'])+' '+an['family']
        paper_count = an.inE('e.kind="Author"', COUNT=True)
        author_list.append(html.Span([html.A(author_text, href="/view/{}".format(an['uid']), target="_blank"),
                                      " ",
                                      dbc.Badge(paper_count, color="info", className="mr-1")]))
    html_authors = html.P(author_list)

    source = n.outN('n.kind=="Source"').one
    html_ref = ""

    files = n.outN('n.kind=="File"', ORDER='e.data.order')
    if len(files)>0:
        path = '/file/'+files[0]['path']
    else:
        path = ''

    groups = n.outN('n.kind="Group"')
    group_list = []
    for group in groups:
        group_count =  group.inE(COUNT=True)
        group_list.append(html.Span([dbc.Badge(group['name'], color="success", pill=True, href="/view/{}".format(group['uid'])),
                                     " ",
                                     dbc.Badge(group_count, color="info"), " "]) )
    groups_html = html.P([
        html.A(["[View ", html.I(className='fa fa-file'),"]"], href=path, target="_blank"),
        " ",
        common.formatReference(n),
        " ",
        html.I(className='fa fa-tags'),' ',
    ] + group_list)

    return dbc.ListGroupItem([
        html_title,
        dbc.ListGroupItemText([
            html_authors,
            #html_abstract,
            groups_html,
        ])
    ])


@app.callback(
    [Output('result-list', 'children'),
     Output('current-page', 'max')],
    [Input('main-input', 'value'),
     Input('current-page', 'value'),
     Input('sort-select','value'),
     Input('type-select','value')]
)
def updateResults(input_value, current_page, sortvalue, typevalue):
    g = app.g

    if current_page is None:
        current_page = 1

    if sortvalue == 'CD':
        order = 'n.data.mtime ASC'
    elif sortvalue == 'CDR':
        order = 'n.data.mtime DESC'
    elif sortvalue == 'PD':
        order = 'n.data.year ASC'
    elif sortvalue == 'PDR':
        order = 'n.data.year DESC'
    else:
        order = 'n.data.mtime'

    if typevalue == 'P':
        searchkind = '(n:Person)'
    elif typevalue == 'G':
        searchkind = '(n:Group)'
    elif typevalue == 'S':
        searchkind = '(n:Source)'
    else:
        searchkind = '(n:Document)'

    search = input_value.strip()
    try:
        if len(search)>0:
            N = g.fetch(searchkind, n_fts=search, COUNT=True)
            # documents, snippet = g.fetch('[n:Document,context]', n_fts=search, context='snippet()',
            #                     LIMIT=PAGE_SIZE, OFFSET=PAGE_SIZE*(current_page-1), ORDER=order)
            documents = g.fetch(searchkind, n_fts=search,
                                LIMIT=PAGE_SIZE, OFFSET=PAGE_SIZE*(current_page-1), ORDER=order)
        else:
            N = g.fetch(searchkind, COUNT=True)
            documents = g.fetch(searchkind,
                                LIMIT=PAGE_SIZE, OFFSET=PAGE_SIZE*(current_page-1), ORDER=order)
    except Exception as msg:
        return dbc.Alert(repr(msg.args), color="danger"), 0
    children = []
    for n in documents:
        if typevalue == 'P':
            item=formatPerson(n)
        elif typevalue == 'G':
            item=formatGroup(n)
        elif typevalue == 'S':
            item=formatSource(n)
        else:
            item=formatDocument(n)
        children.append(item)

    pages = ceil(N/PAGE_SIZE)
    return children, pages


