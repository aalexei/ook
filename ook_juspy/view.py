import justpy as jp
import json
import starlette
from .base import OokPage, Link
from ook_core.ook import OokGraph, getAuthorList, formatReference

async def show(self, msg):
    print(msg)


class ItemView(jp.QDiv):
    def __init__(self, item):
        super().__init__()

        jp.Div(a=self, classes="text-h2", text=item['uid'])


#@jp.SetRoute('/file/{uid}')
async def servepdf(request):
    G = jp.app.state.G
    uid = request.path_params.get('uid')

    item=G.getuid(uid)
    full_path = G.filepath(item)

    with full_path.open('rb') as fp:
        data = fp.read()

    #app.routes.insert(0, starlette.routing.Route('/imagedata/{id}', get_image_data))
    #return starlette.responses.Response(content=data, media_type='application/pdf')
    return starlette.responses.Response(
        content=data,
        #headers={'Content-Disposition':'attachment; filename="name.pdf"'},
        media_type='application/pdf'
    )

async def copy_citekey(self, msg):
    await msg.page.run_javascript(f"navigator.clipboard.writeText('{msg.target.href}')")

@jp.SetRoute('/view/{uid}')
async def view(request):
    G = jp.app.state.G
    uid = request.path_params.get('uid')

    item=G.getuid(uid)

    if item is None:
        raise Exception('No item with requested uid')

    wp = OokPage(dark=True, title="Ook Item")
    content = jp.Div(a=wp.content, classes="row fit items-start")

    kind = item['kind']



    if kind=='Document':
        jp.Div(a=content, classes="text-h4 q-pa-sm", text=item['title'], dense=True)
        wp.page_title.text=item['title']
        wp.title=item['title']

        div=jp.Div(a=content, classes="col-12 text-h6 q-pa-sm")
        for author in getAuthorList(item):
            lnk=Link(a=div, href=f"/view/{author['uid']}")
            jp.Span(a=lnk, text=author['full'], classes="q-pa-sm")

            c=jp.QChip(a=lnk,
                        square=True,
                        dense=True,
                        size="xs",
                        text=author['count'],
                        color="secondary",
                    )


        div = jp.Div(a=content, classes="col-12")
        if 'citekey' in item:
            chip=jp.QChip(a=div,
                          color="gray",
                          square=True,
                          )
            av = jp.QAvatar(a=chip)
            jp.QBtn(a=av,
                    icon="content_copy",
                    href=f"ook:{item['citekey']}",
                    click=copy_citekey,
                    flat=True,
                    dense=True)
            jp.Span(a=chip, text=item['citekey'])
        fref = formatReference(item)
        ref = f"<i>{fref['name']}</i>, {fref['ref']}"
        jp.Div(a=div, classes="text-h6 q-pa-sm", inner_html=ref)

        div=jp.Div(a=content, classes="col-12 text-h6 q-pa-sm")

        if 'citations' in item:
            jp.QIcon(a=div, name="group_work")
        if 'annotated' in item:
            jp.QIcon(a=div, name="create")
        if 'annotate' in item:
            jp.QIcon(a=div, name="create")

        jp.QRating(a=div, value=item.get('rating',0))



        div=jp.Div(a=content, classes="col-12 text-h6 q-pa-sm")
        groups = item.outN('n.kind = "Group"')
        if len(groups)>0:
            div = jp.Div(a=div)

            for g in groups:
                bgcolor = g.get('bgcolor','#eeeeee')
                fgcolor = g.get('fgcolor','#010101')
                lnk=Link(a=div, href=f"/view/{g['uid']}")
                c=jp.QChip(a=lnk,
                            square=True,
                            dense=False,
                            size="xs",
                            icon="bookmark",
                            style=f"background-color: {bgcolor}; color: {fgcolor};",
                            text=g['name'],
                            classes="text-caption")


        jp.Div(a=content,
            classes="text-body1 col-12 q-pa-sm",
            text=item.get('abstract',''),
            )



    elif kind=='Person':
        name = ' '.join(item['given']) + ' ' + item['family']

        jp.Div(a=content, classes="text-h4 q-pa-sm", text=name, dense=True)
        wp.page_title.text=name
        wp.title=name

        # Collect documents by person
        docs = item.inN('e.kind = "Author"')

        columns = [{'name':'year', 'field':'year', 'label':'Year', 'align':'left', 'sortable': True},
                   {'name':'title', 'field':'title', 'label':'Title', 'align':'left', 'sortable': True},
                   {'name':'rating', 'field':'rating', 'label':'Rating', 'align':'left', 'sortable': True},
                   #{'name':'citekey', 'field':'citekey', 'label':'Citekey', 'align':'left'}
                   ]

        data = [{
            'uid':d['uid'],
            'year':d.get('date',[0])[0],
            'title':d.get('title','?'),
            'rating':d.get('rating',''),
        } for d in docs]

        tab = jp.QTable(a=content,
                        title='%d publications in DB:'%len(docs),
                        row_key='uid',
                        classes='col-12',
                        columns=columns,
                        wrap_cells=True,
                        selection="single",
                        dense=True,
                        data=data)

        tab.on('update:selected', show)

        # options = {
        #     'defaultColDef':{
        #         'sortable': True,
        #         'resizable': True,
        #     },
        #     'columnDefs':[
        #         {'headerName':'Year', 'field':'year'},
        #         {'headerName':'Title', 'field':'title', 'flex':1},
        #         {'headerName':'Rating', 'field':'rating'},
        #         ],
        #     'rowData':data,
        #     }
        # grid = jp.AgGrid(a=content, options=options,
        #                  style='height: 200px; width: 100%; margin: 0.25em',
        #                  theme='ag-theme-alpine-dark')




    elif kind=='Group':
        jp.Div(a=content, classes="text-h4 q-pa-sm", text=item['name'], dense=True)
        wp.page_title.text=item['name']
        wp.title=item['name']



    elif kind=='File':

        parent = None
        tmp = item
        for i in range(10):
            # if it's more than 10 deep something is wrong!
            parent = tmp.inN().one
            if parent is None or parent['kind']=='Document':
                break
            tmp=parent

        if parent is None:
            jp.Div(a=content, classes="text-h4 q-pa-sm", text='Parent is None', dense=True)
        else:
            full_path = G.filepath(item)
            wp.page_title.text=parent['title']
            wp.title=parent['title']
            jp.Iframe(a=content, classes="col-12", style="height: 100vh;", src=f"/file/{item['uid']}")



    else:
        jp.Div(a=content, classes="text-h4 q-pa-sm col-12",
                text="Specialised view not implemented"
                )
        wp.page_title.text=''


    div = jp.QDiv(a=content, classes='col-12 q-pa-xl')
    columns = [{'name':'key', 'field':'key', 'label':'Key', 'align':'left'},
               {'name':'value', 'field':'value', 'label':'Value', 'align':'left'}]

    data = [{
        'key':k,
        'value':str(v),
    } for k,v in item.items()]

    jp.QTable(a=div,
              title='Data for item:',
              row_key='key',
              classes='',
              columns=columns,
              #selection="single",
              wrap_cells=True,
              dense=True,
              data=data)

    # t = jp.QMarkupTable(a=content, classes="col-12")
    # th = jp.Thead(a=t)
    # tr = jp.Tr(a=th)
    # jp.Td(a=tr, text='Key')
    # jp.Td(a=tr, text='Value')
    # tb = jp.Tbody(a=t)
    # for k,v in item.data.items():
    #     tr = jp.Tr(a=tb)
    #     jp.Td(a=tr, text=k)
    #     jp.Td(a=tr, text=str(v))


        
    return wp
