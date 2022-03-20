import justpy as jp
import json
from . import base
from ook_core import ook
import starlette

# cmd=view
# citekey=xxx
# cmd=json
# citekey=xxx


@jp.SetRoute('/api')
def api(request):

    cmd = request.query_params.get('cmd','none')
    citekey = request.query_params.get('citekey','')

    G = jp.app.state.G

    if cmd=='view':
        dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)

        if len(dnodes) == 1:
            dnode = dnodes.one
            #wp = jp.WebPage()
            wp = base.OokPage(session_id=request.session_id)
            wp.redirect = '/view/%s'%dnode['uid']
            return wp

        elif len(dnodes) > 1:
            wp = base.OokPage(title="Ook API", session_id=request.session_id)
            row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")

            jp.Div(a=row, classes="text-h4 q-pa-sm", text=f"Multiple '{citekey}' matches", dense=True)
            wp.page_title.text=f"Multiple '{citekey}' matches"
            wp.title=f"{citekey} matches"

            row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
            nl = base.NodeList(a=row, nodes=dnodes)
            # ql = jp.QList(a=row)
            # for dnode in dnodes:
            #     qi=jp.QItem(a=ql)
            #     qis=jp.QItemSection(a=qi)
            #     jp.Link(a=qis, href=f"/view/{dnode['uid']}", text=dnode['uid'])

            return wp

        else:
            # TODO search for Missing with citekey
            mnode = G.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey',citekey=citekey).one
            if mnode is not None:
                wp = jp.WebPage()
                wp.redirect = '/view/%s'%mnode['uid']
                return wp
            else:
                raise Exception('citekey %s not found'%citekey)

    elif cmd=='details':
        dnodes = G.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)

        data = {'citekey':citekey, 'title':'Unknown', 'names':'', 'ref':'', 'year':0}

        if len(dnodes) == 1:
            dnode = dnodes.one
            data['title'] = dnode.get('title','')
            ref = ook.formatReference(dnode)
            data['ref']=ref.get('plain','')
            if 'author' in dnode:
                names = dnode['author']
            elif 'editor' in dnode:
                names = dnode['editor']
            else:
                names = []

            names2 = []
            for name in names:
                given = ' '.join([f[0] for f in name.get('given',[])])
                names2.append(f"{given} {name.get('family','')}")
            data['names'] = ', '.join(names2)

            data['year'] = dnode.get('date',[0])[0]

        return starlette.responses.JSONResponse(
            data
        )


    data = {'cmd':cmd, 'citekey':citekey}

    wp = base.OokPage(title="Ook API", session_id=request.session_id)
    wp.html = json.dumps(data)
    return wp

# class CiteToJSONHandler(util.BaseHandler):
#     def set_default_headers(self):
#         self.set_header("Content-Type", 'application/json')

#     def get(self, citekey):

#         g=self.settings['g']
#         dnodes = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)

#         data = {'citekey':citekey, 'title':'Unknown', 'names':'', 'ref':''}
#         if len(dnodes) == 1:
#             dnode = dnodes.one
#             data['title'] = dnode.get('title','')
#             ref = formatReference(dnode)
#             data['ref']=ref.get('plain','')
#             if 'author' in dnode:
#                 names = dnode['author']
#             elif 'editor' in dnode:
#                 names = dnode['editor']
#             else:
#                 names = []

#             names2 = []
#             for name in names:
#                 given = ' '.join([f[0] for f in name.get('given',[])])
#                 names2.append(f"{given} {name.get('family','')}")
#             data['names'] = ', '.join(names2)


#         self.write(json.dumps(data))

# class CiteHandler(util.BaseHandler):
#     def get(self, citekey):

#         g=self.settings['g']
#         dnodes = g.fetch('(n:Document)',WHERE='n.data.citekey = :citekey',citekey=citekey)

#         if len(dnodes) == 1:
#             dnode = dnodes.one
#             self.redirect('/view/%s'%dnode['uid'])
#         elif len(dnodes) > 1:
#             self.render("view_citekeys.html", citekey=citekey, nodes=dnodes)

#         else:
#             # TODO search for Missing with citekey
#             mnode = g.fetch('(n:Missing)',WHERE='n.data.citekey = :citekey',citekey=citekey).one
#             if mnode is not None:
#                 self.redirect('/view/%s'%mnode['uid'])
#             else:
#                 raise tornado.web.HTTPError(status_code=404, log_message="citekey %s not found"%citekey)
