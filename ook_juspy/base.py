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

async def menu_click(self, msg):
    wp = msg.page
    await wp.drawer.run_method('toggle()', msg.websocket)

async def dark_mode_toggle(self, msg):
    wp = msg.page
    msg.page.dark = wp.dark_mode_toggle.value
    await msg.page.set_dark_mode(msg.page.dark)

async def fullscreen_mode_toggle(self, msg):
    await msg.page.toggle_full_screen()

class OokPage(jp.QuasarPage):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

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
                               v_model="drawer",
                               side='right',
                               elevated=True,
                               overlay=True,
                               width=200,
                               )
        sa = jp.QScrollArea(a=self.drawer, classes="fit")
        # self.drawer.run_method('hide()',None)


        jp.QItemLabel(a=sa,
                      text="Controls",
                      header=True)

        self.drawer_list = jp.QList(a=sa)


        end_list = jp.QList(a=sa)
        # Dark mode toggle
        qi = jp.QItem(a=end_list, v_ripple=True)
        qis = jp.QItemSection(a=qi)
        self.dark_mode_toggle=jp.QToggle(a=qis,
                                         label="Dark Mode",
                                         v_model="value",
                                         value=True,
                                         input=self.dark_mode_toggle)

        # Full screen toggle
        qi = jp.QItem(a=end_list, v_ripple=True)
        qis = jp.QItemSection(a=qi)
        jp.QToggle(a=qis,
                   label="Fullscreen",
                   v_model="fs_value",
                   value=False,
                   input=self.fullscreen_mode_toggle)


        #
        # Page content
        #
        pc = jp.QPageContainer(a=lay)
        self.content = jp.QPage(a=pc,
                                padding=False,
                                #classes="full-width row q-gutter-sm q-py-sm justify-around"
                                )


    def run(self, request):
        return self

    async def dark_mode_toggle(self, msg):
        wp = msg.page
        msg.page.dark = wp.dark_mode_toggle.value
        await msg.page.set_dark_mode(msg.page.dark)

    async def fullscreen_mode_toggle(self, msg):
        await msg.page.toggle_full_screen()

    async def page_ready(self, msg):
        pass
