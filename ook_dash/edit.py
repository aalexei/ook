import dash_core_components as dcc
import dash_html_components as html
import dash_bootstrap_components as dbc
from dash.dependencies import Input, Output, State

from ook_core import ook
from ook_core.graphydb import Graph

from .app import app

layout = [
    dbc.Row([
        dbc.Col([
            
            html.Div(id='item-edit-content'),
        ]),
    ]),
]

g = Graph((ook.DB_PATH/"graph.db").as_posix())

def format_for_edit(n):

    content = ook.unparse(n)

    return html.Div([
        html.H3('Editing: {uid} ({kind})'.format(**n)),
        dbc.Textarea(id='edit-area', value=content, rows=20),
        html.Div([
            dbc.Button("Save", id="edit-save", color="success", className="mr-1"),
        ]),
        html.Div(id='item-edit-feedback'),
    ])


@app.callback(
    Output('item-edit-content', 'children'),
    [Input('url', 'pathname')]
)
def update_node(pathname):
    uid = pathname[len('/edit/'):]

    n = g.getuid(uid)

    if n is None:
        out = html.Div('Item is None')
    else:
        out = format_for_edit(n)
    return out

def format_error(error):
    out = []
    for k,v in error.items():
        out.append(html.Div([k,': ','; '.join(v)]))
    return out


@app.callback(
    Output('item-edit-feedback', 'children'),
    [Input('edit-save', 'n_clicks')],
    [State('edit-area', 'value'),
     State('url', 'pathname')]
)
def edited_values(clicks, value, pathname):

    uid = pathname[len('/edit/'):]
    n = g.getuid(uid)

    try:
        params = ook.parse(value)
    except ook.EditValidateError as error:
        return dbc.Alert(format_error(error.args[0]), color="danger")

    datakeys = list(n.data.keys())
    added = []
    changed = []
    deleted = []
    for key in datakeys:
        if key in ook.skipfields:
            continue
        elif key not in params:
            deleted.append(key)
            del n.data[key]
        elif n[key]!=params[key]:
            changed.append(key)
            n[key]=params[key]

    for key in params.keys():
        if key not in datakeys:
            n['key'] = params[key]
            added.append(key)

    summary = []
    if len(added)>0:
        summary.append(html.Span(['Added: [', ', '.join(added),'] ']))
    if len(changed)>0:
        summary.append(html.Span(['Changed: [', ', '.join(changed),'] ']))
    if len(deleted)>0:
        summary.append(html.Span(['Deleted: [', ', '.join(deleted),'] ']))

    if len(summary)==0 :
        return ''
    else:
        #n.data.save()
        return  dbc.Alert(summary)

