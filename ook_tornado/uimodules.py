import tornado.web

def bracket(value, minimum, maximum):
    return max(min(value, maximum),minimum)


pagination_template='''<div class="ui pagination menu">
<a class="item" href="{url}&page={pre}">Previous</a>
{links}
<a class="item"  href="{url}&page={nex}">Next</a>
</div>
'''

class Pagination(tornado.web.UIModule):
    def render(self, page, max_page, url):

        page = bracket(page, 1, max_page)

        # do some fancy stepping between sets and lists
        pages = list({bracket(a,1,max_page) for a in [1, max_page]+list(range(page-2,page+3))})

        pages.sort()
        out = []
        for b,p in zip([0]+pages[:-1],pages):
            if b!=p-1:
                out.append('<div class="disabled item">&hellip;</div>')
            if page==p:
                out.append('<div class="active item">{p}</div>'.format(p=page))
            else:
                out.append('<a class="item" href="{url}&page={p}">{p}</a>'.format(p=p, url=url))

        pre = page-1 if page>1 else 1
        nex = page+1 if page<max_page else max_page

        html = pagination_template.format(links='\n'.join(out), pre=pre, nex=nex, url=url)

        return html


