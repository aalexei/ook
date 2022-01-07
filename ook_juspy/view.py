import justpy as jp
import json
from .base import OokPage
from ook_core.ook import OokGraph, getAuthorList, formatReference


class ItemView(jp.QDiv):
    def __init__(self, item):
        super().__init__()

        jp.Div(a=self, classes="text-h2", text=item['uid'])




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

        div=jp.Div(a=content, classes="col-12 text-h6 q-pa-sm")
        for author in getAuthorList(item):
            lnk=jp.Link(a=div, href=f"/view/{author['uid']}", style="text-decoration:none", target="_blank")
            jp.Span(a=lnk, text=author['full'], classes="q-pa-sm")

            c=jp.QChip(a=lnk,
                        square=True,
                        dense=True,
                        size="xs",
                        text=author['count'],
                        color="secondary",
                    )

        fref = formatReference(item)
        ref = f"<i>{fref['name']}</i>, {fref['ref']}"

        jp.Div(a=content, classes="col-12 text-h6 q-pa-sm", inner_html=ref)

        div=jp.Div(a=content, classes="col-12 text-h6 q-pa-sm")

        groups = item.outN('n.kind = "Group"')
        if len(groups)>0:
            div = jp.Div(a=div)

            for g in groups:
                bgcolor = g.get('bgcolor','#eeeeee')
                fgcolor = g.get('fgcolor','#010101')
                lnk=jp.Link(a=div, href=f"/view/{g['uid']}", target="_blank", style="text-decoration:none")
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



    else:
        jp.Div(a=content, classes="text-h4 q-pa-sm col-12",
               text="Specialised view not implemented"
               )

        t = jp.QMarkupTable(a=content, classes="col-12")
        th = jp.Thead(a=t)
        tr = jp.Tr(a=th)
        jp.Td(a=tr, text='Key')
        jp.Td(a=tr, text='Value')
        tb = jp.Tbody(a=t)
        for k,v in item.data.items():
            tr = jp.Tr(a=tb)
            jp.Td(a=tr, text=k)
            jp.Td(a=tr, text=str(v))


        
    return wp
