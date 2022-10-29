import justpy as jp
import os, sys, socket, json

from . import base

async def info_page_ready(self, msg):
    await msg.page.run_javascript("doqr()")

@jp.SetRoute('/info')
async def info(request):
    if not base.loggedin(request):
        return jp.redirect('/login')
    wp = base.OokPage(title="DB Info", session_id=request.session_id, highcharts_theme='high-contrast-dark')
    wp.info_btn.disable=True
    wp.page_title.text="DB Info"

    # s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # try:
    #     # doesn't even have to be reachable
    #     s.connect(('10.255.255.255', 1))
    #     IP = s.getsockname()[0]
    # except:
    #     IP = '127.0.0.1'
    # finally:
    #     s.close()

    # # TODO read in port
    # iplocation = "http://{}:8888".format(IP)

    # row = jp.Div(a=wp.content, classes="row items-start justify-around")

    # card = jp.QCard(a=row, classes="col-shrink")
    # csec = jp.QCardSection(a=card)
    # jp.Div(a=csec, text="Location", classes="text-h6")
    # jp.Div(a=csec, text=iplocation, classes="text-subtitle2")
    # div1 = jp.Div(a=card)
    # jp.Img(a=div1, id="qrcode")

    # wp.head_html =""" <script src="/static/js/qrious.min.js"></script>
    # <script>
    # function doqr() {
    # var qr = new QRious({
    #     element: document.getElementById('qrcode'),
    #     size: 200,
    #     value: '%s'
    # })
    # };
    # </script>
    # """%(iplocation)

    # wp.on('page_ready', info_page_ready)

    row = jp.Div(a=wp.content, classes="row items-center justify-around")
    G = jp.app.state.G
    stats = G.stats
    nl, nv = zip(*(stats['Node kinds'].items()))
    chart = jp.Pie(a=row,
                   data=nv,
                   labels=nl,
                   classes="col")
    chart.options.title.text = "Nodes"
    #chart.options.tooltip.pointFormat = "{point.percentage:.1f}%"
    chart.options.tooltip.pointFormat = "{point.y}"
    chart.options.plotOptions.pie.dataLabels.format = "<b>{point.name}</b>"
    chart.options.chart.backgroundColor = '#00000000'

    el, ev = zip(*(stats['Edge kinds'].items()))
    chart = jp.Pie(a=row,
                   data=ev,
                   labels=el,
                   classes="col")
    chart.options.title.text = "Edges"
    # chart.options.tooltip.pointFormat = "{point.percentage:.1f}%"
    chart.options.tooltip.pointFormat = "{point.y}"
    chart.options.plotOptions.pie.dataLabels.format = "<b>{point.name}</b>"
    chart.options.chart.backgroundColor = '#00000000'

    row = jp.Div(a=wp.content, classes="row items-center justify-around")

    for label, value in [
            ("Nodes",stats['Total nodes']),
            ("Edges",stats['Total edges']),
            ("Changes",stats['Changes']),
            ("File size",stats['File size']),
    ]:
        ca=jp.QCard(a=row, classes="col-shrink text-center")
        cas=jp.QCardSection(a=ca)
        jp.Div(a=cas, classes="text-h6 text-weight-light", text=str(value))
        jp.Div(a=cas, classes="text-subtitle2", text=label)

    return wp
