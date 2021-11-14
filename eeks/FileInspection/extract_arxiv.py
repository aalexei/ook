from ook_core.eek import Eek
import os, subprocess, re
from datetime import date

MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

def extractArxivInfo(line):

    # Include the arxiv line so we can refine the regex
    data = {'src_preprint':line}
    data['source'] = {'name':'arXiv', 'type':'archive'}

    # ID style from 2007
    so = re.search(r'arXiv:(?P<eprint>\d{4}\.\d{4,5})(?P<v>(v\d+))', line)

    # Note the version is not used in searching on the arxiv to get the metadata
    # so treat it as side information to be tresented separately

    if so:
        data['preprintversion'] = int(so.group('v')[1:])
        data['preprintid'] = so.group('eprint')

    so = re.search(r' \[(?P<class>[\w\-\.]+)\] ', line)
    if so:
        data['preprintclass'] = so.group('class')

    # ID style pre 2007
    so = re.search(r'arXiv:(?P<class>[\w\-\.]+)/(?P<eprint>\d{7})\s*(?P<v>(v\d+))', line)
    if so:
        data['preprintversion'] = int(so.group('v')[1:])
        data['preprintclass'] = so.group('class')
        data['preprintid'] = so.group('eprint')

    # Date string
    so = re.search(r'(?P<day>\d{1,2})\s+(?P<month>\w{3})\s+(?P<year>\d{4})', line)
    if so and so.group('month') in MONTHS:
        d = date(int(so.group('year')), MONTHS.index(so.group('month'))+1 , int(so.group('day')))
        data['date'] = d.isoformat()

    return data


class identifyARXIVEek(Eek):
    type = "File Inspection"
    priority = 1.4

    
    def run(self, sourcepath, textpath):

        if textpath.exists():

            # read only the beginning of the file
            with textpath.open(errors='ignore') as fp:
                fulltext = fp.read(8000)

            soarxiv = re.search(r'^\s*(?P<line>arXiv:.*)\s*$', fulltext, re.MULTILINE)
            if soarxiv:
                line = soarxiv.group('line')

                data = extractArxivInfo(line)
                return data
        else:
            return {}

# ===============================================================================
if __name__ == "__main__":

    # Test above code on pdfs on commandline
    import sys, pprint
    from pathlib import Path
    import subprocess

    eekA = identifyARXIVEek()

    source =  Path(sys.argv[1])
    text = Path('/tmp/text_of_paper.txt')
    
    subprocess.call(["pdftotext", source.as_posix(), text.as_posix()])


    data = eekA.run(None,text)

    pprint.pprint(data)
