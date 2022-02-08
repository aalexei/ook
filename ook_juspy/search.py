import justpy as jp
from . import base
from math import ceil

from ook_core.ook import OokGraph, getAuthorList, formatReference


class NodeList(jp.QList):
    '''
    Widget for displaying list of nodes
    '''

    def __init__(self, **kwargs):

        self.bordered = False
        self.separator = True
        self.classes = "col-12"

        super().__init__(**kwargs)

    def setNodes(self, nodes):

        self.delete_components()

        for n in nodes:
            qi = jp.QItem(a=self, classes="text-body1")



            if n['kind'] == 'Document':
                qis = jp.QItemSection(a=qi, thumbnail=True)
                #av = jp.QAvatar(a=qis, size="xl")
                lnk=base.Link(a=qis, href=f"/view/{n['var_file']['uid']}")
                jp.Img(a=lnk, src=f"/static/img/{n['var_file']['icon']}")

                qis = jp.QItemSection(a=qi)
                lnk=base.Link(a=qis, href=f"/view/{n['uid']}")
                jp.Span(a=lnk, text=n.get('title',''), classes="text-left text-h6 text-weight-light")

                # authors = ', '.join([a['full'] for a in getAuthorList(n)])
                # lab = jp.QItemLabel(a=qis, text=authors, caption=True)
                lab = jp.QItemLabel(a=qis)
                for author in getAuthorList(n):
                    base.PersonSpan(a=lab, node=author, classes="q-mr-sm text-weight-light")
                    # lnk = Link(a=lab, href=f"/view/{author['uid']}", classes="text-subtitle1")
                    # sp=jp.Span(a=lnk, text=author['full'])

                    # c=jp.QBadge(a=sp,
                    #             align="top",
                    #             #square=True,
                    #             #dense=True,
                    #             size="xs",
                    #             transparent=True,
                    #             #outline=True,
                    #             text=author['count'],
                    #             color="indigo-4",
                    #         )
                    # TODO change full to var_fullname, or provide functions

                lab = jp.QItemLabel(a=qis, caption=True)
                fref = formatReference(n)
                lnk = base.Link(a=lab, href=f"/view/{fref['uid']}")
                jp.I(a=lnk, text=fref['name'])
                jp.Span(a=lab, inner_html=f" {fref['ref']}")


                div = jp.Div(a=qis)
                if 'citations' in n:
                    jp.QIcon(a=div, name="group_work")
                if 'annotated' in n:
                    jp.QIcon(a=div, name="create")
                if 'annotate' in n:
                    # XXX why annotate and annotated?
                    jp.QIcon(a=div, name="create")
                groups = n.outN('n.kind = "Group"')
                if len(groups)>0:

                    for g in groups:
                        base.GroupChip(a=div, node=g)
                        # bgcolor = g.get('bgcolor','#eeeeee')
                        # fgcolor = g.get('fgcolor','#010101')
                        # lnk=Link(a=div, href=f"/view/{g['uid']}")
                        # jp.QChip(a=lnk,
                        #            square=True,
                        #            dense=True,
                        #            #size="xs",
                        #            icon="bookmark",
                        #            text=g['name'],
                        #            style=f"background-color: {bgcolor}; color: {fgcolor};",
                        #            classes="text-caption")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QCheckbox(a=qis,
                             v_model="toggle_value",
                             dense=True,
                             size="xs",
                             keep_color=True)
                rat = jp.QRating(a=qis,
                           size="1em",
                           value=n.get('rating',0),
                           color="indigo-4",
                           classes="q-py-sm")

                rat.item = n
                rat.on('input', base.ratingChange)


            elif n['kind'] == 'Person':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Person.svg")

                qis = jp.QItemSection(a=qi)
                lnk=base.Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['var_name'], classes="text-left text-h6 text-weight-light")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_doc_count'])



            elif n['kind'] == 'Group':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Group.svg")

                qis = jp.QItemSection(a=qi)
                lnk=base.Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['name'], classes="text-left text-h6 text-weight-light")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_doc_count'])



            elif n['kind'] == 'Missing':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Unknown.svg")

                qis = jp.QItemSection(a=qi)
                lnk=base.Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['citekey'], classes="text-left text-h6 text-weight-light")
                jp.QItemLabel(a=qis, text=n['reference'], caption=True)

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_cite_count'])



            elif n['kind'] == 'Source':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Source.svg")

                qis = jp.QItemSection(a=qi)
                lnk=base.Link(a=qis, href=f"/view/{n['uid']}")
                jp.QItemLabel(a=lnk, text=n['name'], classes="text-left text-h6 text-weight-light")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_doc_count'])




class NodeSearch(jp.QDiv):
    '''
    Widget for searching nodes and listing matches
    '''

    nodes_per_page = 20
    sort_orders = {
        "Document":{"Modified":'n.data.mtime DESC',
                    "Created":'n.data.ctime DESC',
                    "Title":'n.data.title COLLATE NOCASE ASC',
                    "Rating":'n.data.rating DESC',
                    "Year":'json_extract(n.data.date, "$[0]") DESC'},
        "Person":{"Modified":'n.data.mtime DESC',
                  "Created":'n.data.ctime DESC',
                  "Family":'n.data.family ASC',
                  "Publications":'n.data.var_doc_count DESC'},
        "Group":{"Modified":'n.data.mtime DESC',
                 "Created":'n.data.ctime DESC',
                 "Name":'n.data.name COLLATE NOCASE ASC',
                 "Items":'n.data.var_doc_count DESC'},
        "Source":{"Modified":'n.data.mtime DESC',
                  "Created":'n.data.ctime DESC',
                  "Name":'n.data.name COLLATE NOCASE ASC',
                  "Items":'n.data.var_doc_count DESC'},
        "Missing":{"Modified":'n.data.mtime DESC',
                   "Created":'n.data.ctime DESC',
                   "Citekey":'n.data.citekey DESC',
                   "Cites":'n.data.var_cite_count DESC'},
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        #self.set_classes("full-width row q-pa-sm justify-around")

        self.kind_select = jp.QSelect(a=self,
                                      options=["Document","Person","Group","Source","Missing"],
                                      value="Document",
                                      input=self.kind_selection_change,
                                      outlined=True,
                                      classes="col",
                                      label="Type",
                                      dense=True)

        self.node_filter = jp.QInputChange(a=self,
                                           outlined=True,
                                           label="Filter",
                                           clearable=True,
                                           classes="col-6",
                                           dense=True)
        self.node_filter.on('change', self.filter_change)

        self.sort_order = jp.QSelect(a=self,
                                      options=list(self.sort_orders["Document"].keys()),
                                      value="Modified",
                                      input=self.sort_order_change,
                                      outlined=True,
                                      classes="col",
                                      label="Sort",
                                      dense=True)

        # self.node_list = jp.QList(a=self,
        #                            bordered=False,
        #                            separator=True,
        #                            classes="col-12")
        self.node_list = NodeList(a=self)

        div = jp.Div(a=self, classes="flex flex-center")
        self.pager = jp.QPagination(a=div,
                                    max=20,
                                    max_pages=6,
                                    boundary_numbers=True)
        self.pager.on('input', self.pager_change)

        #await self.update_node_list()


    async def filter_change(self, msg):
        self.pager.value = 1
        await self.update_node_list()

    async def kind_selection_change(self, msg):
        self.pager.value = 1
        self.sort_order.options = list(self.sort_orders[self.kind_select.value].keys())
        self.sort_order.value = "Modified"
        self.node_filter.value = ''
        # self.sort_reversed.value = False
        await self.update_node_list()

    async def sort_order_change(self, msg):
        self.pager.value = 1
        await self.update_node_list()

    async def pager_change(self, msg):
        #print('\n\nPAGER: ', msg.target.value, self.pager.value)
        await self.update_node_list()

    async def update_node_list(self):


        G = jp.app.state.G

        kind = self.kind_select.value

        if kind not in ["Document","Person","Group","Source","Missing"]:
            kind = "Document"

        filt = self.node_filter.value

        page = self.pager.value
        offset = (page-1)*self.nodes_per_page

        sortorder = self.sort_orders[kind][self.sort_order.value]

        collectionchain = '(n:{})'.format(kind)

        if len(filt)>0:
            N = G.fetch(collectionchain, n_fts=filt, COUNT=True)
            nodes = G.fetch(collectionchain, n_fts=filt, ORDER=sortorder,
                            LIMIT=self.nodes_per_page, OFFSET=offset)
        else:
            N = G.fetch(collectionchain,
                            LIMIT=self.nodes_per_page, COUNT=True)
            nodes = G.fetch(collectionchain, ORDER=sortorder,
                            LIMIT=self.nodes_per_page, OFFSET=offset)

        self.pager.max = ceil(N/self.nodes_per_page)

        self.node_list.setNodes(nodes)



@jp.SetRoute('/')
async def search(request):

    if not base.loggedin(request):
        return jp.redirect('/login')

    wp = base.OokPage(session_id=request.session_id)
    wp.page_title = f"Search {jp.app.state.G.dbname}"
    wp.title = f"Ook search {jp.app.state.G.dbname}"
    wp.search_btn.disable=True

    search = NodeSearch(a=wp.content,
                        classes="full-width row q-gutter-sm q-py-sm justify-around")
    await search.update_node_list()

    return wp
