import justpy as jp
from . import base
from math import ceil

from ook_core.ook import OokGraph, getAuthorList, formatReference


#
# /
#
@jp.SetRoute('/')
async def search(request):

    if not base.loggedin(request):
        return jp.redirect('/login')

    wp = base.OokPage(session_id=request.session_id)
    #wp.search_btn.disable=True

    G = jp.app.state.G
    query = request.query_params.get('query', None)

    if query is None:
        #
        # Be default show recent documents
        #
        #nodes = G.fetch("(n:Document)", ORDER='json_extract(n.data.date, "$[0]") DESC', LIMIT=40)
        nodes = G.fetch("(n:Document)", ORDER='n.data.mtime DESC', LIMIT=40)
        base.NodeList(a=wp.content,
                      nodes=nodes,
                      title="Recently Modified Documents")
        wp.page_title = f"{jp.app.state.G.dbname}"
        wp.title = f"{jp.app.state.G.dbname}"
    else:
        #
        # Perform search
        #
        wp.data['query'] = query
        nodes = G.fetch("(n)", n_fts=query, ORDER='n.data.mtime DESC', LIMIT=100)
        base.NodeList(a=wp.content,
                      nodes=nodes,
                      title=f'Query: "{query}"')
        wp.page_title = f"Search"
        wp.title = f"Search"

    return wp
