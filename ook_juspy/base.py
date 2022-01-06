import justpy as jp

async def menu_click(self, msg):
    wp = msg.page
    await wp.left_drawer.run_method('toggle()', msg.websocket)

async def dark_mode_toggle(self, msg):
    wp = msg.page
    msg.page.dark = wp.dark_mode_toggle.value
    await msg.page.set_dark_mode(msg.page.dark)

async def fullscreen_mode_toggle(self, msg):
    await msg.page.toggle_full_screen()

class OokPage(jp.QuasarPage):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        d = jp.Div(a=self, classes='q-pa-md q-gutter-sm')
        lay = jp.QLayout(a=d,
                         view="HHH Lpr lFr",
                         container=True,
                         style="height: 99vh;",
                         classes="shadow-2 rounded-borders")

        #
        # Header
        #
        h=jp.QHeader(a=lay, elevated=True)
        tb = jp.QToolbar(a=h, classes="bg-blue-grey-8")
        jp.QBtn(a=tb,
                flat=True,
                round=True,
                dense=True,
                icon='menu',
                click=menu_click)
        self.page_title=jp.QToolbarTitle(a=tb, text="Ook: house_of_wisdom")
        jp.QSpace(a=tb)
        jp.QBtn(a=tb,
                icon="account_circle",
                flat=True,
                round=True,
                dense=True)

        #
        # Left Drawer
        #
        self.left_drawer=jp.QDrawer(a=lay,
                                    v_model="drawerleft",
                                    elevated=True,
                                    width=200,
                                    show_if_above=True)
        sa = jp.QScrollArea(a=self.left_drawer, classes="fit")

        jp.QItemLabel(a=sa,
                      text="Controls",
                      header=True)

        self.left_drawer_list = jp.QList(a=sa)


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
