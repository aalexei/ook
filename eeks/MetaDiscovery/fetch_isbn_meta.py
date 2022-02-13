from ook_core.eek import Eek
import logging
import re
import urllib.request, urllib.parse
import json

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
def convertDate(text):
    '''
    Dates in cross ref represented as '2012' or 'February 1, 2005'
    Convert to variable length list of ints: [year,month,day] e.g. [2018, 5, 30]
    '''
    so = re.search(r'(14|15|16|17|18|19|20)(\d\d)', text)
    if so:
        date = [int(so.group(1)+so.group(2))]
        text = re.sub(r'(14|15|16|17|18|19|20)(\d\d)','', text)
    else:
        # should at a minimum have a year
        raise Exception(f"Couldn't convert date '{text}'")

    for month in MONTHS:
        if re.search(month, text, re.I):
            date.append(MONTHS.index(month)+1)
            text = re.sub(month, '', text, re.I)

    if len(date)==1:
        for month in MONTHS:
            if re.search(month[:3], text, re.I):
                date.append(MONTHS.index(month)+1)
                text = re.sub(month[:3], '', text, re.I)

    if len(date)==2:
        so = re.search(r'(\d+)', text)
        if so:
            d = int(so.group(1))
            if 1<=d<=31:
                date.append(d)

    return date

def parseOpenlibrary(data):
    out = {}
    if 'title' in data:
        out['title'] = data['title']
    if 'subtitle' in data:
        out['title'] = out.get("title","")+": "+data['subtitle']
    if 'url' in data:
        out['url'] = data['url']

    if 'authors' in data:
        As = []
        for author in data['authors']:
            a = author['name'].split()
            As.append({'family':a[-1], 'given':a[:-1]})
        out['author'] = As

    if 'publish_date' in data:
        out['date'] = convertDate(data['publish_date'])

    if 'publishers' in data:
        pub = {'type':'publisher'}
        p = data['publishers'][0]
        pub['name'] = p['name']
        if 'publish_places' in data:
            pub['location'] = data['publish_places'][0]['name']
        out['source'] = pub

    return out


def fetchOpenlibrary(isbn):

    url = f'http://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data'
    logging.info('Querying %s', url)
    with urllib.request.urlopen(url) as response:
        raw = response.read()
        logging.debug('Got response %s',raw)
        data = json.loads(raw)

    key = 'ISBN:'+isbn
    if key in data:
        return data[key]
    else:
        return None

class fetchISBNMeta(Eek):
    type = "Meta Discovery"
    priority = 1.1
    
    def run(self, item):

        data = {}

        if 'isbn' in item:
            logging.debug("Fetching ISBN %s", item['isbn'])

            # isbn field is a list of isbn's, go off fist
            data = fetchOpenlibrary(item['isbn'][0])
            data = parseOpenlibrary(data)

        return data
