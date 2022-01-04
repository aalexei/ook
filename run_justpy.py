#!/usr/bin/env python3
import os, sys, socket, json
from pathlib import Path
from math import ceil

from ook_core.ook import OokGraph, getAuthorList, formatReference
from ook_core.eek import collectEeks

from ook_juspy.graph import graph_stylesheet

import argparse, logging
# logging.basicConfig(
#     format='%(levelname)s:%(message)s',
#     level=logging.INFO,
#     )

import justpy as jp

async def menu_click(self, msg):
    wp = msg.page
    await wp.left_drawer.run_method('toggle()', msg.websocket)

async def page_ready(self, msg):
    wp = msg.page
    await msg.page.run_javascript(""" doqr(); """)

async def row_dclick(self, msg):
    #wp = msg.page
    #print(msg.rowData[msg.rowIndex])
    print(msg.data)

async def dark_mode_toggle(self, msg):
    wp = msg.page
    msg.page.dark = wp.dark_mode_toggle.value
    await msg.page.set_dark_mode(msg.page.dark)

async def fullscreen_mode_toggle(self, msg):
    await msg.page.toggle_full_screen()


async def show(*attr):
    print(attr)



class NodeSearch(jp.QDiv):
    '''
    Widget for searching nodes and listing matches
    '''

    nodes_per_page = 20
    sort_orders = {
        "Document":{"Modified":'n.data.mtime DESC',
                    "Title":'n.data.title COLLATE NOCASE ASC',
                    # "Citekey":'n.data.citekey DESC',
                    "Rating":'n.data.rating DESC',
                    "Year":'json_extract(n.data.date, "$[0]") DESC'},
        "Person":{"Modified":'n.data.mtime DESC',
                "Family":'n.data.family ASC',
                  "Publications":'n.data.var_doc_count DESC'},
        "Group":{"Modified":'n.data.mtime DESC',
                "Name":'n.data.name COLLATE NOCASE ASC',
                "Items":'n.data.var_doc_count DESC'},
        "Source":{"Modified":'n.data.mtime DESC',
                "Name":'n.data.name COLLATE NOCASE ASC',
                  "Items":'n.data.var_doc_count DESC'},
        "Missing":{"Modified":'n.data.mtime DESC',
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

        self.node_list = jp.QList(a=self,
                                   bordered=False,
                                   separator=True,
                                   classes="col-12")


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
        # self.sort_reversed.value = False
        await self.update_node_list()

    async def sort_order_change(self, msg):
        self.pager.value = 1
        await self.update_node_list()

    async def pager_change(self, msg):
        #print('\n\nPAGER: ', msg.target.value, self.pager.value)
        await self.update_node_list()

    async def update_node_list(self):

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

        nlist = self.node_list
        nlist.delete_components()

        for n in nodes:
            qi = jp.QItem(a=nlist, classes="text-body1")

            if n['kind'] == 'Document':
                qis = jp.QItemSection(a=qi, thumbnail=True)
                #av = jp.QAvatar(a=qis, size="xl")
                lnk=jp.Link(a=qis, href=f"/?view=item&uid={n['uid']}")
                jp.Img(a=lnk, src=f"/static/img/{n['var_file']['icon']}")

                qis = jp.QItemSection(a=qi)
                #jp.QItemLabel(a=qis, inner_html='<a class="text-blue-grey-6 text-bold" style="text-decoration: none;" href="/view/{}" target="_blank">{}</a>'.format(n['uid'], n.get('title','')))
                jp.QItemLabel(a=qis, text=n.get('title',''))
                authors = ', '.join([a['full'] for a in getAuthorList(n)])
                jp.QItemLabel(a=qis, text=authors, caption=True)
                fref = formatReference(n)
                ref = f"<i>{fref['name']}</i>, {fref['ref']}"
                jp.QItemLabel(a=qis, inner_html=ref, caption=True)

                groups = n.outN('n.kind = "Group"')
                if len(groups)>0:
                    div = jp.Div(a=qis)

                    for g in groups:
                        bgcolor = g.get('bgcolor','#eeeeee')
                        fgcolor = g.get('fgcolor','#010101')
                        c=jp.QChip(a=div,
                                   square=True,
                                   dense=True,
                                   size="xs",
                                   icon="bookmark",
                                   style=f"background-color: {bgcolor}; color: {fgcolor};",
                                   text=g['name'],
                                   classes="text-caption")

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QToggle(a=qis, v_model="toggle_value", dense=True, color="yellow", size="xs", keep_color=True)
                jp.QRating(a=qis, size="1em", value=n.get('rating',0), classes="q-py-sm")

            elif n['kind'] == 'Person':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Person.svg")

                qis = jp.QItemSection(a=qi)
                jp.QItemLabel(a=qis, text=n['var_name'])

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_doc_count'])

            elif n['kind'] == 'Group':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Group.svg")

                qis = jp.QItemSection(a=qi)
                jp.QItemLabel(a=qis, text=n['name'])

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_doc_count'])

            elif n['kind'] == 'Missing':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Unknown.svg")

                qis = jp.QItemSection(a=qi)
                jp.QItemLabel(a=qis, text=n['citekey'])
                jp.QItemLabel(a=qis, text=n['reference'], caption=True)

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_cite_count'])

            elif n['kind'] == 'Source':
                qis = jp.QItemSection(a=qi, avatar=True)
                av = jp.QAvatar(a=qis, size="xl", square=True)
                jp.Img(a=av, src=f"/static/img/Source.svg")

                qis = jp.QItemSection(a=qi)
                jp.QItemLabel(a=qis, text=n['name'])

                qis = jp.QItemSection(a=qi, side=True, top=True)
                jp.QItemLabel(a=qis, text=n['var_doc_count'])

# prototype for setting up a paralel API
@jp.SetRoute('/hello')
def greeter(request):
    wp = jp.WebPage()
    name = request.query_params.get('name', 'world')
    wp.html = json.dumps({"value": f"hello {name}"})
    print(request.app.state.G)
    return wp

class Info(jp.QDiv):
    '''
    Widget displaying info for DB
    '''

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # doesn't even have to be reachable
            s.connect(('10.255.255.255', 1))
            IP = s.getsockname()[0]
        except:
            IP = '127.0.0.1'
        finally:
            s.close()

        iplocation = "http://{}:8000".format(IP)

        card = jp.QCard(a=self)
        csec = jp.QCardSection(a=card)
        jp.Div(a=csec, text="Location", classes="text-h6")
        jp.Div(a=csec, text=iplocation, classes="text-subtitle2")

        div1 = jp.Div(a=card)
        jp.Img(a=div1, id="qrcode")

@jp.SetRoute('/info')
def search(request):
    wp = jp.QuasarPage(dark=True, title="Ook")


    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # doesn't even have to be reachable
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except:
        IP = '127.0.0.1'
    finally:
        s.close()

    iplocation = "http://{}:8000".format(IP)

    wp.head_html =""" <script src="/static/js/qrious.min.js"></script>
    <script>
    function doqr() {
     var qr = new QRious({
         element: document.getElementById('qrcode'),
         size: 200,
         value: '%s'
    })
    };
    doqr();
    </script>
    """%(iplocation)
    wp.on('page_ready', page_ready)
    d = jp.Div(a=wp, classes='q-pa-md q-gutter-sm')
    lay = jp.QLayout(a=d, view="HHH Lpr lFr", container=True, style="height: 99vh;", classes="shadow-2 rounded-borders")

    #
    # Header
    #
    h=jp.QHeader(a=lay, elevated=True)
    tb = jp.QToolbar(a=h, classes="bg-blue-grey-8")
    jp.QBtn(a=tb, flat=True, round=True, dense=True, icon='menu', click=menu_click)
    jp.QToolbarTitle(a=tb, text="Ook: house_of_wisdom")
    jp.QSpace(a=tb)
    jp.QBtn(a=tb, icon="account_circle", flat=True, round=True, dense=True)

    #
    # Left Drawer
    #
    wp.left_drawer=jp.QDrawer(a=lay, v_model="drawerleft", elevated=True, width=200,
                              show_if_above=True)
    sa = jp.QScrollArea(classes="fit", a=wp.left_drawer)
    ml = jp.QList(a=sa)
    jp.QItemLabel(a=ml, text="Controls", header=True)

    for name,link in [("Search","/"),("Info","/info")]:
        qi=jp.QItem(a=ml, clickable=True, v_ripple=True)
        qis=jp.QItemSection(a=qi)
        lnk=jp.Link(a=qis, href=link)
        jp.QItemLabel(a=lnk, text=name)

    # Dark mode toggle
    qi = jp.QItem(a=sa, v_ripple=True)
    qis = jp.QItemSection(a=qi)
    wp.dark_mode_toggle=jp.QToggle(a=qis, label="Dark Mode", v_model="value", value=True, input=dark_mode_toggle)
    jp.QToggle(a=qis, label="Fullscreen", v_model="fs_value", value=False, input=fullscreen_mode_toggle)

    # IP address
    pc = jp.QPageContainer(a=lay)
    page = jp.QPage(a=pc, padding=False)

    card = jp.QCard(a=page)
    csec = jp.QCardSection(a=card)
    jp.Div(a=csec, text="Location", classes="text-h6")
    jp.Div(a=csec, text=iplocation, classes="text-subtitle2")
    div1 = jp.Div(a=card)
    jp.Img(a=div1, id="qrcode")

    return wp


class GraphPage(jp.QuasarPage):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.on('page_ready', self.page_ready)

        self.elements = {'nodes':[
            {'data':{'id':'1','label':'node1'}},
            {'data':{'id':'2','label':'node2'}},
            ],
                         'edges':[]}

        self.head_html ="""
        <style>
        #cy {
            width: 100%;
            height: 100vh;
            position: absolute;
            left: 0;
            top: 0;
            float: left;
            /* display: block; */
            border: 1px solid #cccccc;
        }
        </style>
        <script src="/static/js/cytoscape.min.js"></script>
        <script src="/static/js/cytoscape-cxtmenu.js"></script>
        <script src="/static/js/cytoscape-compound-drag-and-drop.js"></script>
        """

        d = jp.Div(a=self, classes='q-pa-md q-gutter-sm')
        lay = jp.QLayout(a=d, view="HHH Lpr lFr", container=True, style="height: 99vh;", classes="shadow-2 rounded-borders")

        #
        # Header
        #
        h=jp.QHeader(a=lay, elevated=True)
        tb = jp.QToolbar(a=h, classes="bg-blue-grey-8")
        jp.QBtn(a=tb, flat=True, round=True, dense=True, icon='menu', click=menu_click)
        jp.QToolbarTitle(a=tb, text="Ook: house_of_wisdom")
        jp.QSpace(a=tb)
        jp.QBtn(a=tb, icon="account_circle", flat=True, round=True, dense=True)

        #
        # Left Drawer
        #
        self.left_drawer=jp.QDrawer(a=lay, v_model="drawerleft", elevated=True, width=200,
                                show_if_above=True)
        sa = jp.QScrollArea(classes="fit", a=self.left_drawer)
        ml = jp.QList(a=sa)
        jp.QItemLabel(a=ml, text="Controls", header=True)

        for name,link in [("Search","/"),("Info","/info")]:
            qi=jp.QItem(a=ml, clickable=True, v_ripple=True)
            qis=jp.QItemSection(a=qi)
            lnk=jp.Link(a=qis, href=link)
            jp.QItemLabel(a=lnk, text=name)

        # Dark mode toggle
        qi = jp.QItem(a=sa, v_ripple=True)
        qis = jp.QItemSection(a=qi)
        self.dark_mode_toggle=jp.QToggle(a=qis, label="Dark Mode", v_model="value", value=True, input=self.dark_mode_toggle)

        pc = jp.QPageContainer(a=lay)
        page = jp.QPage(a=pc, padding=False)


        cydiv = jp.Div(a=page,id="cy")

        self.elements['nodes']=[]
        nodes = G.fetch('(n:Document)')
        for n in nodes[:30]:
            node = {'data':{'id':n['uid'], 'label':n.get('title','???'), 'kind':n['kind']}}
            self.elements['nodes'].append(node)


    async def dark_mode_toggle(self, msg):
        wp = msg.page
        msg.page.dark = wp.dark_mode_toggle.value
        await msg.page.set_dark_mode(msg.page.dark)

    async def page_ready(self, msg):
        #wp = msg.page
        print('page_ready')
        await self.run_javascript("""
        cyto = cytoscape({
            container: document.getElementById('cy'), // container to render in
            elements: %s,
            style: %s,
            layout: {name: 'cose', animate: false},
        });

         cyto.cxtmenu({
     selector: 'node, edge',
     commands: [
         { content: '<i class="eye icon"></i>View Page',
           select: function(ele){
               window.open("/view/"+ele.id());
         }},

         { content: '<i class="eye icon"></i>Nearest Neighbours',
           select: function(ele){
               window.open('/graph/nn/'+ele.id());
         }},

         { content: '<i class="edit icon"></i>Edit',
           select: function(ele){
               window.open("/edit/"+ele.id());
         }},

         { content: '<i class="circle icon"></i>Select',
           select: function(ele){
               ele.select();
         }},
 ]});

 cyto.cxtmenu({
     selector: 'core',

     commands: [
         { content: '<i class="expand arrows alternate icon"></i>Fit',
           select: function(){
               cy.fit();
         }},

         { content: 'bg2',
           select: function(){
               console.log( 'bg2' );
         }}
 ]});

 cyto.compoundDragAndDrop({

 });

        """%(json.dumps(self.elements), json.dumps(graph_stylesheet)))

# @jp.SetRoute('/graph')
# def search(request):
#     wp = jp.QuasarPage(dark=True, title="Ook")

class OokPage(jp.QuasarPage):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.on('page_ready', self.page_ready)

        d = jp.Div(a=self, classes='q-pa-md q-gutter-sm')
        lay = jp.QLayout(a=d, view="HHH Lpr lFr", container=True, style="height: 99vh;", classes="shadow-2 rounded-borders")

        #
        # Header
        #
        h=jp.QHeader(a=lay, elevated=True)
        tb = jp.QToolbar(a=h, classes="bg-blue-grey-8")
        jp.QBtn(a=tb, flat=True, round=True, dense=True, icon='menu', click=menu_click)
        jp.QToolbarTitle(a=tb, text="Ook: house_of_wisdom")
        jp.QSpace(a=tb)
        jp.QBtn(a=tb, icon="account_circle", flat=True, round=True, dense=True)

        #
        # Left Drawer
        #
        self.left_drawer=jp.QDrawer(a=lay, v_model="drawerleft", elevated=True, width=200,
                                show_if_above=True)
        sa = jp.QScrollArea(classes="fit", a=self.left_drawer)
        ml = jp.QList(a=sa)
        jp.QItemLabel(a=ml, text="Controls", header=True)

        qi=jp.QItem(a=ml, clickable=True, v_ripple=True, click=self.search_switch)
        qis=jp.QItemSection(a=qi)
        jp.QItemLabel(a=qis, text="Search")

        qi=jp.QItem(a=ml, clickable=True, v_ripple=True, click=self.info_switch)
        qis=jp.QItemSection(a=qi)
        jp.QItemLabel(a=qis, text="Info")

        # Dark mode toggle
        qi = jp.QItem(a=sa, v_ripple=True)
        qis = jp.QItemSection(a=qi)
        self.dark_mode_toggle=jp.QToggle(a=qis, label="Dark Mode", v_model="value", value=True, input=self.dark_mode_toggle)

        jp.QToggle(a=qis, label="Fullscreen", v_model="fs_value", value=False,
                   input=self.fullscreen_mode_toggle)

        pc = jp.QPageContainer(a=lay)
        self.page = jp.QPage(a=pc, padding=False)

        self.content_search = NodeSearch(classes="full-width row q-gutter-sm q-py-sm justify-around")
        self.content_info = Info(classes="full-width row q-gutter-sm q-py-sm justify-around")

        self.page.add(self.content_search)

    async def info_switch(self, msg):
        self.page.remove(self.content_search)
        self.page.add(self.content_info)

    async def search_switch(self, msg):
        self.page.remove(self.content_info)
        self.page.add(self.content_search)

    async def dark_mode_toggle(self, msg):
        wp = msg.page
        msg.page.dark = wp.dark_mode_toggle.value
        await msg.page.set_dark_mode(msg.page.dark)

    async def fullscreen_mode_toggle(self, msg):
        await msg.page.toggle_full_screen()

    async def page_ready(self, msg):
        pass





# @jp.SetRoute('/')
def search(request):
    wp = jp.QuasarPage(dark=True, title="Ook")
    d = jp.Div(a=wp, classes='q-pa-md q-gutter-sm')
    lay = jp.QLayout(a=d, view="HHH Lpr lFr", container=True, style="height: 99vh;", classes="shadow-2 rounded-borders")

    #
    # Header
    #
    h=jp.QHeader(a=lay, elevated=True)
    tb = jp.QToolbar(a=h, classes="bg-blue-grey-8")
    jp.QBtn(a=tb, flat=True, round=True, dense=True, icon='menu', click=menu_click)
    jp.QToolbarTitle(a=tb, text="Ook: house_of_wisdom")
    jp.QSpace(a=tb)
    jp.QBtn(a=tb, icon="account_circle", flat=True, round=True, dense=True)

    #
    # Left Drawer
    #
    wp.left_drawer=jp.QDrawer(a=lay, v_model="drawerleft", elevated=True, width=200,
                              show_if_above=True)
    sa = jp.QScrollArea(classes="fit", a=wp.left_drawer)
    ml = jp.QList(a=sa)
    jp.QItemLabel(a=ml, text="Controls", header=True)
    for name,link in [("Search","/"),("Info","/info")]:
        qi=jp.QItem(a=ml, clickable=True, v_ripple=True)
        qis=jp.QItemSection(a=qi)
        lnk=jp.Link(a=qis, href=link)
        jp.QItemLabel(a=lnk, text=name)

    # Dark mode toggle
    qi = jp.QItem(a=sa, v_ripple=True)
    qis = jp.QItemSection(a=qi)
    wp.dark_mode_toggle=jp.QToggle(a=qis, label="Dark Mode", v_model="value", value=True, input=dark_mode_toggle)
    jp.QToggle(a=qis, label="Fullscreen", v_model="fs_value", value=False, input=fullscreen_mode_toggle)

    #
    # Search page
    #
    pc = jp.QPageContainer(a=lay)
    page = jp.QPage(a=pc, padding=False)

    NodeSearch(a=page, classes="full-width row q-gutter-sm q-py-sm justify-around")


    return wp


jp.Route('/graph', lambda: GraphPage(dark=True, title="Ook"))
jp.Route('/', lambda: OokPage(dark=True, title="Ook"))


parser = argparse.ArgumentParser(description='Run Ook reference manager')

parser.add_argument("dbfile", nargs='?',  help='DB file')
parser.add_argument("-v",  action='store_true', help="be verbose")

args = parser.parse_args()

dbdirpath = Path(args.dbfile).expanduser().resolve()
if not dbdirpath.exists():
    raise Exception('db does not exit')

G = OokGraph((dbdirpath/"graph.db").as_posix())

jp.app.state.G = G

jp.justpy()
