from ook.eeks import Eek
from ook.core import bibtex
import logging

class BibTeX(Eek):
    type = "Item Info"
    priority = 0.5
    title = "BibTeX"

    def run(self, item):

        response = f'<pre>{bibtex.toBibEntry(item)}</pre>'

        return response
