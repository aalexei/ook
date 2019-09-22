import dash
import dash_core_components as dcc
import dash_html_components as html
import dash_bootstrap_components as dbc
from dash.dependencies import Input, Output
import flask

from pathlib import Path

from ook_core import ook
from ook_core.graphydb import Graph

from ook_dash.app import app
from ook_dash import search, view, edit

#
# layout
#
navbar = dbc.NavbarSimple(
    children=[
        dbc.DropdownMenu(
            nav=True,
            in_navbar=True,
            id='context-menu',
            label="Menu",
        ),
    ],
    brand="Ook",
    brand_href="/",
    sticky="top",
    color="#594E78",
    dark=True,
)

app.layout = html.Div([
    dcc.Location(id='url', refresh=False),
    navbar,
    dbc.Container(id='page-content', className="mt-4")
])

#
# Serve files directly
#
@app.server.route("/file/<path:path>")
def get_file(path):
    return flask.send_from_directory(ook.FILES_PATH, path)

#
# Routing to different apps
#
@app.callback(
    [Output('page-content', 'children'),
    Output('context-menu', 'children')],
    [Input('url', 'pathname')])
def display_page(pathname):
    if pathname is None or pathname == '/':
        return search.layout, []

    elif pathname.startswith('/view'):
        uid = pathname[len('/view/'):]
        return view.layout, [dbc.DropdownMenuItem("Edit Item", href='/edit/{}'.format(uid))]

    elif pathname.startswith('/edit'):
        uid = pathname[len('/edit/'):]
        return edit.layout, [dbc.DropdownMenuItem("View Item", href='/view/{}'.format(uid))]

    else:
        return '404'



if __name__ == '__main__':
    app.run_server(debug=True)
