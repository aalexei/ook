# this is a separate file to avoid circular import dependencies
import dash
import dash_bootstrap_components as dbc

app = dash.Dash(__name__)
app.title = "Ook"
server = app.server
app.config.suppress_callback_exceptions = True

