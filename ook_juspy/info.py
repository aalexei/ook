import justpy as jp
import os, sys, socket, json

from .base import OokPage

async def info_page_ready(self, msg):
    await msg.page.run_javascript("doqr()")

@jp.SetRoute('/info')
async def info(request):
    wp = OokPage(title="Ook Info", session_id=request.session_id)
    wp.info_btn.disable=True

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

    row = jp.Div(a=wp.content, classes="row fit items-center q-px-sm")
    card = jp.QCard(a=row)
    csec = jp.QCardSection(a=card)
    jp.Div(a=csec, text="Location", classes="text-h6")
    jp.Div(a=csec, text=iplocation, classes="text-subtitle2")

    div1 = jp.Div(a=card)
    jp.Img(a=div1, id="qrcode")

    wp.head_html =""" <script src="/static/js/qrious.min.js"></script>
    <script>
    function doqr() {
    var qr = new QRious({
        element: document.getElementById('qrcode'),
        size: 200,
        value: '%s'
    })
    };
    </script>
    """%(iplocation)

    wp.on('page_ready', info_page_ready)

    print(request.app.state.G)

    return wp
