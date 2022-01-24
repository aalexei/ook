import justpy as jp

class Link2(jp.Span):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.classes="q-pa-xs"
        self.style="hover:bg-blue-700;"
        self.ripple=True

        def default_click(self, msg):
            print('click on ', self.href)
            return True

        self.on('click', default_click)

class Link(jp.QBtn):
    def __init__(self, **kwargs):

        super().__init__(**kwargs)
        self.flat = True
        self.dense = True
        self.no_caps = True
        self.align = 'left'
        self.padding = "none"
        #self.stretch = False
        #self.classes = "text-left"
        self.type = 'a'


class Link3(jp.Link):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.style = 'text-decoration:none;'
        #self.tex_color = 'text-black'

async def dissmiss(self, msg):
    msg.target.show=False

async def menu_click(self, msg):
    wp = msg.page
    #wp.data['drawer'] = not wp.data['drawer']
    await wp.drawer.run_method('toggle()', msg.websocket)

async def dark_mode_toggle(self, msg):
    wp = msg.page
    msg.page.dark = wp.dark_mode_toggle.value
    await msg.page.set_dark_mode(msg.page.dark)

async def fullscreen_mode_toggle(self, msg):
    await msg.page.toggle_full_screen()

async def ratingChange(self, msg):
    if msg.target.value == 0:
        if 'rating' in  msg.target.item:
            del msg.target.item['rating']
    else:
        msg.target.item['rating'] = msg.target.value

    msg.target.item.save()
    #print(msg.target.item, msg.target.value)

class OokPage(jp.QuasarPage):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.data = {'drawer':False}

        session = jp.app.state.sessions.setdefault(self.session_id, {})


        #d = jp.Div(a=self, classes='q-pa-sm q-gutter-sm')
        d = jp.Div(a=self)
        lay = jp.QLayout(a=d,
                         view="hHh lpR fFf",
                         container=False,
                         #style="height: 100vh;",
                         #classes="shadow-2 rounded-borders"
                         )

        #
        # Header
        #
        h=jp.QHeader(a=lay, elevated=True)
        tb = jp.QToolbar(a=h, classes="bg-blue-grey-8")
        # jp.QToolbarTitle(a=tb, text="Ook")
        jp.QBtn(a=tb,
                type="a",
                href="/",
                text="Ook",
                #flat=True,
                #dense=True,
                no_caps=True,
                )
        self.page_title=jp.QToolbarTitle(a=tb, classes="text-subtitle1", text="Ook database")
        jp.QSpace(a=tb)
        jp.QBtn(a=tb,
                icon="account_circle",
                flat=True,
                round=True,
                dense=True)
        jp.QBtn(a=tb,
                flat=True,
                round=True,
                dense=True,
                icon='menu',
                click=menu_click)


        #
        # Drawer
        #
        self.drawer=jp.QDrawer(a=lay,
                               #v_model="drawer",
                               model=[self, "drawer"],
                               value=self.data['drawer'],
                               side='right',
                               elevated=True,
                               #overlay=True,
                               width=200,
                               )
        sa = jp.QScrollArea(a=self.drawer, classes="fit")
        # self.drawer.run_method('hide()',None)


        jp.QItemLabel(a=sa,
                      text="Controls",
                      header=True)

        pre_list = jp.QList(a=sa)

        self.search_btn = jp.QBtn(a=pre_list,
                text='Search',
                icon='search',
                href='/',
                type='a',
                flat=True,
                classes="full-width",
                align="between")

        self.info_btn = jp.QBtn(a=pre_list,
                text='Info',
                icon='info',
                href='/info',
                type='a',
                flat=True,
                classes="full-width",
                align="between")

        self.drawer_list = jp.QList(a=sa)

        post_list = jp.QList(a=sa)

        # Dark mode toggle
        if 'darkmode' not in session:
            session['darkmode'] = False
        self.dark = session['darkmode']

        jp.QBtn(a=post_list,
                text='Dark/Light',
                click=self.dark_mode_toggle,
                icon='ion-contrast',
                flat=True,
                classes="full-width",
                align="between")

        # Full screen toggle
        jp.QBtn(a=post_list,
                text='Fullscreen',
                v_model="fs_value",
                value=False,
                icon='ion-expand',
                flat=True,
                classes="full-width",
                align="between",
                click=self.fullscreen_mode_toggle)



        #
        # Page content
        #
        pc = jp.QPageContainer(a=lay)
        self.banner = jp.QBanner(a=pc,
                                 rounded=True,
                                 classes="bg-orange",
                                 text="",
                                 click=dissmiss,
                                 show=False,
                                 )
        self.banner.action_slot = jp.QBtn(label="Dissmiss")
        self.content = jp.QPage(a=pc,
                                #padding=False,
                                #classes="full-width row q-gutter-sm q-py-sm justify-around"
                                classes="q-px-sm",
                                )

        self.notification = jp.QNotify(a=self, position='top-right', closeBtn='Close')

    def run(self, request):
        return self

    def afterNotify(self, msg):
        self.notification.notify=False

    async def dark_mode_toggle(self, msg):
        wp = msg.page

        session = jp.app.state.sessions.setdefault(msg.session_id, {})
        if 'darkmode' not in session:
            session['darkmode'] = False

        session['darkmode'] = not session['darkmode']

        msg.page.dark = session['darkmode']
        await msg.page.set_dark_mode(msg.page.dark)

        # msg.page.dark = wp.dark_mode_toggle.value
        # await msg.page.set_dark_mode(msg.page.dark)

    async def fullscreen_mode_toggle(self, msg):
        await msg.page.toggle_full_screen()

    # async def page_ready(self, msg):
    #     pass


class GroupChip(Link):
    def __init__(self, **args):
        super().__init__(**args)
        g = self.node
        bgcolor = g.get('bgcolor','#eeeeee')
        fgcolor = g.get('fgcolor','#010101')
        self.href = f"/view/{g['uid']}"
        c=jp.QChip(a=self,
                    square=True,
                    dense=False,
                    size="xs",
                    #icon="bookmark",
                    style=f"background-color: {bgcolor}; color: {fgcolor};",
                    #text=g['name'],
                    classes="text-caption col-min")
        jp.QAvatar(a=c, text=g.get('var_doc_count',0), color="blue-grey-3")
        jp.Span(a=c, text=g['name'])


class PersonSpan(Link):

    def __init__(self, **args):
        super().__init__(**args)

        self.href=f"/view/{self.node['uid']}"
        sp=jp.Span(a=self, text=self.node['full'])

        c=jp.QBadge(a=sp,
                    align="top",
                    #square=True,
                    #dense=True,
                    size="xs",
                    classes="q-ml-xs",
                    transparent=True,
                    #outline=True,
                    text=self.node['count'],
                    color="indigo-4",
                )
        # self.default_slot = sp
