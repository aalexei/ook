'''
Pagination of result lists. Count the results, make a Page, then fetch with LIMIT=page.size, OFFSET=page.offset.
Rendered with the pagination macro in templates/partials/pagination.html.
'''
from dataclasses import dataclass
from ..config import settings

@dataclass
class Page:
    number: int     # 1-based, clamped to the available pages
    size: int
    total: int

    @property
    def pages(self):
        return max(1, -(-self.total // self.size))

    @property
    def offset(self):
        return (self.number - 1) * self.size

    @property
    def first(self):
        '''1-based index of the first item shown'''
        return min(self.offset + 1, self.total)

    @property
    def last(self):
        return min(self.offset + self.size, self.total)

    def window(self, around=2):
        '''
        Page numbers to show as buttons: first, last and those near the current page; None marks a gap
        '''
        shown = sorted({1, self.pages} | set(range(max(1, self.number - around), min(self.pages, self.number + around) + 1)))
        out = []
        for n in shown:
            if out and n > out[-1] + 1:
                out.append(None)
            out.append(n)
        return out

def make_page(number, total, size=None):
    size = size or settings.page_size
    page = Page(1, size, total)
    page.number = min(max(1, number), page.pages)
    return page
