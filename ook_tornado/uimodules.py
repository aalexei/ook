import tornado.web

def bracket(value, minimum, maximum):
    return max(min(value, maximum),minimum)

pagination_template='''<nav class="pagination is-centered" role="navigation" aria-label="pagination">
<ul class="pagination-list">
{links}
</ul>
</nav>
'''

class Pagination(tornado.web.UIModule):
    def render(self, page, max_page):

        page = bracket(page, 1, max_page)

        # do some fancy stepping between sets and lists
        pages = list({bracket(a,1,max_page) for a in [1, max_page]+list(range(page-2,page+3))})

        pages.sort()
        out = []
        for b,p in zip([0]+pages[:-1],pages):
            if b!=p-1:
                out.append('<li><span class="pagination-ellipsis">&hellip;</span></li>')
            if page==p:
                out.append('<li><a class="pagination-link is-current" aria-label="Page {p}" aria-current="page">{p}</a></li>'.format(p=page))
            else:
                out.append('<li><a class="pagination-link" aria-label="Goto page {p}">{p}</a></li>'.format(p=p))

        html = pagination_template.format(links='\n'.join(out))

        return html


