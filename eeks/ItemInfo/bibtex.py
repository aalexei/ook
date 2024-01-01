from ook_core.eek import Eek
from ook_core import bibtex
import logging
# import re
# import urllib.request, urllib.parse
# import json

class BibTeX(Eek):
    type = "Item Info"
    priority = 0.5
    title = "Item BibTeX"

    def run(self, item):

        response = f'<pre>{bibtex.toBibEntry(item)}</pre>'

        return response
