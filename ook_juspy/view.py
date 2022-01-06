import justpy as jp
from .base import OokPage


class ItemView(jp.QDiv):
    def __init__(self, item):
        super().__init__()

        jp.Div(a=self, classes="text-h2", text=item['uid'])



@jp.SetRoute('/view/{uid}')
async def view(request):
    wp = OokPage(dark=True, title="Ook Item")

    return wp
