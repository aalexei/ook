from ook_core.eek import Eek
import logging
from ook_core import ook

class OrgRoam(Eek):
    type = "Item Info"
    priority = 0.5
    title = "Org-roam"

    def run(self, item):

        ltitle = item.get('title','')
        lkey = item.get('citekey','')
        lref = ook.formatReference(item).get('plain','')

        # Following copied from api/detail
        if 'author' in item:
            names = item['author']
        elif 'editor' in item:
            names = item['editor']
        else:
            names = []

        names2 = []
        for name in names:
            given = ' '.join([f[0] for f in name.get('given',[])])
            names2.append(f"{given} {name.get('family','')}")
        lnames = ', '.join(names2)

        text = f"#+title: {ltitle}\n#+author: {lnames}\n#+description: {lref}\n\n"
        response = f'<pre>{text}</pre>'

        return response
