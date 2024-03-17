from ook_core.eek import Eek
import os, subprocess, re
from datetime import date

isbnpatterns = [
    re.compile(r'ISBN ?(\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*[\dx]) '), # ISBN-13
    re.compile(r'ISBN ?(\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*\d[\- ]*[\dx]) '), #ISBN-10
]

dashes = re.compile(r'[\u002D\u058A\u05BE\u1400\u1806\u2010-\u2015\u2E17\u2E1A\u2E3A\u2E3B\u2E40\u301C\u3030\u30A0\uFE31\uFE32\uFE58\uFE63\uFF0D]')

def checksum(isbn):

    if isbn[-1]=='x':
        c = 'x'

    elif len(isbn)==13:
        tot = 0
        for i in [1,3,5,7,9,11]:
            tot+=int(isbn[i-1])
        for i in [2,4,6,8,10,12]:
            tot+=3*int(isbn[i-1])
        r = (10-tot%10)
        if r ==10:
            r=0

        c = str(r)

    elif len(isbn)==10:
        tot = 0
        for i,w in enumerate([10,9,8,7,6,5,4,3,2]):
            tot += w*int(isbn[i])
        r = (11 - tot%11)%11

        c = str(r).upper()

    return c

def extractISBN(line):

    # text might be OCRed, transform anything like a dash to an ascii dash
    line = dashes.sub('-', line)

    line = line.lower()
    # collapse some variants to make matching easier
    line = re.sub(r'(isbns|isbn-10|isbn-13|isbn 10|isbn 13|isbn)', 'ISBN', line)
    # get rid of some punctuation that messes things up
    line = re.sub(r'[:,\.;]',' ', line)
    # collapse whitespaces to single spaces
    line = re.sub(r'\s+',' ', line).strip()

    for p in isbnpatterns:
        so = p.search(line)
        if so:
            isbn = so.group(1)
            break
    else:
        isbn = None

    if isbn is not None:
        isbn = re.sub(r'[\- ]','',isbn)

        # Discard if checksum wrong
        if isbn[-1]!=checksum(isbn):
            isbn = None

    return isbn

class identifyISBNEek(Eek):
    type = "File Inspection"
    priority = 1.2

    def run(self, sourcepath, textpath):

        if textpath.exists():

            # read only the beginning of the file
            with textpath.open(errors='ignore') as fp:
                lines = fp.readlines(8000)

            for i,line in enumerate(lines):
                if 'isbn' in line.lower():
                    segment = ' '.join(lines[i:min(i+5,len(lines))])
                    data = {'src_isbn':segment}
                    isbn = extractISBN(segment)
                    if isbn is not None:
                        # isbn field should be a list of isbn's like crossref
                        data['isbn'] = [isbn]
                    return data

        return {}
