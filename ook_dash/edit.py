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
        dbc.Alert(id='edit-feedback')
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

@app.callback(
    Output('edit-feedback', 'children'),
    [Input('edit-save', 'n_clicks')],
    [State('edit-area', 'value'),
     State('url', 'pathname')]
)
def edited_values(clicks, value, pathname):

    uid = pathname[len('/edit/'):]
    n = g.getuid(uid)

    params = ook.parse(value)

    # XXX Save to database
    # remove deleted parameters
    keys = params.keys()
    datakeys = list(n.data.keys())
    changes = []
    for key in datakeys:
        if key in ook.skipfields:
            continue
        elif key not in params:
            changes.append(key)
            del n.data[key]
        elif n[key]!=params[key]:
            changes.append(key)
            n[key]=params[key]

    if len(changes)==0:
        return ''
    else:
        #n.data.save()
        return 'Changed '+', '.join(changes)

