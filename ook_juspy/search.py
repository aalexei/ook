import justpy as jp
from . import base
from math import ceil

from ook_core.ook import OokGraph, getAuthorList, formatReference

# class NodeSearch(jp.QDiv):
#     '''
#     Widget for searching nodes and listing matches
#     '''
#     # nodes_per_page = 20
#     # sort_orders = {
#     #     "Document":{"Modified":'n.data.mtime DESC',
#     #                 "Created":'n.data.ctime DESC',
#     #                 "Title":'n.data.title COLLATE NOCASE ASC',
#     #                 "Rating":'n.data.rating DESC',
#     #                 "Year":'json_extract(n.data.date, "$[0]") DESC'},
#     #     "Person":{"Modified":'n.data.mtime DESC',
#     #               "Created":'n.data.ctime DESC',
#     #               "Family":'n.data.family ASC',
#     #               "Publications":'n.data.var_doc_count DESC'},
#     #     "Group":{"Modified":'n.data.mtime DESC',
#     #              "Created":'n.data.ctime DESC',
#     #              "Name":'n.data.name COLLATE NOCASE ASC',
#     #              "Items":'n.data.var_doc_count DESC'},
#     #     "Source":{"Modified":'n.data.mtime DESC',
#     #               "Created":'n.data.ctime DESC',
#     #               "Name":'n.data.name COLLATE NOCASE ASC',
#     #               "Items":'n.data.var_doc_count DESC'},
#     #     "Missing":{"Modified":'n.data.mtime DESC',
#     #                "Created":'n.data.ctime DESC',
#     #                "Citekey":'n.data.citekey DESC',
#     #                "Cites":'n.data.var_cite_count DESC'},
#     #     "Any":{"Modified":'n.data.mtime DESC',
#     #            "Created":'n.data.ctime DESC'},
#     # }

#     def __init__(self, **kwargs):
#         super().__init__(**kwargs)

#         #self.set_classes("full-width row q-pa-sm justify-around")

#         # self.kind_select = jp.QSelect(a=self,
#         #                               options=["Document","Person","Group","Source","Missing","Any"],
#         #                               value="Document",
#         #                               input=self.kindSelectionChange,
#         #                               outlined=True,
#         #                               classes="col",
#         #                               label="Type",
#         #                               dense=True)

#         self.node_filter = jp.QInputChange(a=self,
#                                            outlined=True,
#                                            label="Filter",
#                                            clearable=True,
#                                            classes="col-6",
#                                            dense=True)
#         self.node_filter.on('change', self.filterChange)

#         # self.sort_order = jp.QSelect(a=self,
#         #                              options=list(self.sort_orders["Document"].keys()),
#         #                              value="Modified",
#         #                              input=self.sortOrderChange,
#         #                              outlined=True,
#         #                              classes="col",
#         #                              label="Sort",
#         #                              dense=True)

#         self.node_list = base.NodeList(a=self, kind="Any")

#         # div = jp.Div(a=self, classes="flex flex-center")
#         # self.pager = jp.QPagination(a=div,
#         #                             max=20,
#         #                             max_pages=6,
#         #                             boundary_numbers=True,
#         #                             color="secondary",
#         #                             text_color="info",
#         #                             active_color="negative",
#         #                             #classes="bg-secondary"
#         #                             )
#         # self.pager.on('input', self.pagerChange)


#     async def filterChange(self, msg):
#         #self.pager.value = 1
#         page = msg.page
#         filter = self.node_filter.value
#         if len(filter)>0:
#             page.display_url = "?filter=%s"%filter
#         await self.updateNodeList()

#     # async def kindSelectionChange(self, msg):
#     #     #self.pager.value = 1
#     #     self.sort_order.options = list(self.sort_orders[self.kind_select.value].keys())
#     #     self.sort_order.value = "Modified"
#     #     self.node_filter.value = ''
#     #     # self.sort_reversed.value = False
#     #     await self.updateNodeList()

#     # async def sortOrderChange(self, msg):
#     #     #self.pager.value = 1
#     #     await self.updateNodeList()

#     # async def pagerChange(self, msg):
#     #     await self.updateNodeList()

#     async def updateNodeList(self):

#         G = jp.app.state.G

#         # kind = self.kind_select.value

#         # if kind not in ["Document","Person","Group","Source","Missing","Any"]:
#         #     kind = "Document"

#         kind = "Any"
#         filt = self.node_filter.value

#         # page = self.pager.value
#         # offset = (page-1)*self.nodes_per_page

#         # sortorder = self.sort_orders[kind][self.sort_order.value]

#         if kind=="Any":
#             collectionchain = '(n)'
#         else:
#             collectionchain = '(n:{})'.format(kind)

#         sortorder = "n.data.mtime DESC"
#         if len(filt)>0:
#             #N = G.fetch(collectionchain, n_fts=filt, COUNT=True)
#             #nodes = G.fetch(collectionchain, n_fts=filt, ORDER=sortorder,
#             #                LIMIT=self.nodes_per_page, OFFSET=offset)
#             nodes = G.fetch(collectionchain, n_fts=filt, ORDER=sortorder)
#         else:
#             # N = G.fetch(collectionchain,
#             #                 LIMIT=self.nodes_per_page, COUNT=True)
#             # nodes = G.fetch(collectionchain, ORDER=sortorder,
#             #                 LIMIT=self.nodes_per_page, OFFSET=offset)
#             nodes = G.fetch(collectionchain, ORDER=sortorder)

#         #self.pager.max = ceil(N/self.nodes_per_page)

#         self.node_list.setNodes(nodes)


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
