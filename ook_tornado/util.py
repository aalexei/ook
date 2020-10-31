import tornado.web
import logging
from pathlib import Path
log = logging.getLogger("tornado.application")

def formatReference(doc):

    year = doc.get('date',[None])[0]

    if doc['type']=='preprint':
        pid = doc.get('preprintid','P???')
        pclass = doc.get('preprintclass','P???')
        formatted = "[{}] {} ({})".format(pclass, pid, year)

    elif doc['type']=='article':
        if 'articleid' in doc:
            page = doc['articleid']
        else:
            page = doc.get('startpage','A???')
        volume = doc.get('volume','A???')
        formatted = "<b>{}</b>, {} ({})".format(volume, page, year)

    elif doc['type']=='book':
        formatted = '({})'.format(year)

    else:
        formatted = "??? ({})".format(year)


    source = doc.outN('n.kind=="Source"').one
    if source is None:
        suid = '???'
        journal = '???'
    else:
        suid = source['uid']
        if 'abbreviation' in source:
            journal = source['abbreviation']
        else:
            journal = source['name']


    ref = {'ref': formatted, 'name':journal, 'uid':suid}

    return ref


graph_stylesheet=[
    {'selector': 'edge',
        'style': {'target-arrow-shape': 'triangle',
                'curve-style': 'bezier',
                'text-rotation':'autorotate',
                'label':'data(label)',
                'text-wrap':'wrap',
                'color':'gray',
                'font-size':4}},

    {'selector': 'node',
        'style': {'content': 'data(label)', 'font-size':3,
                'width':'40px',
                'text-wrap':'wrap', 'text-max-width':'30px',
                'text-halign':'center', 'text-valign':'center'}},

    {'selector': '.Document',
        'style': {'shape': 'rectangle',
                  'background-color':'#B6CEB6'}},

    {'selector': '.Group',
        'style': {'shape': 'oval',
                  'background-color':'#82A396'}},

    {'selector': '.Person',
        'style': {'shape': 'circle',
                  'background-color':'#708BA3'}},

    {'selector': '.Source',
        'style': {'shape': 'octagon',
                  'background-color':'#737492'}},

    {'selector': 'node:selected',
        'style': {'background-color':'#f0eaaf'}},

    {'selector': 'edge:selected',
        'style': {'line-color':'#f0eaaf',
                  'target-arrow-color': '#f0eaaf'}},
]

def defaultLabel(n):
    if n['kind']=='Document':
        label = n.get('title','???')
    elif n['kind']=='Person':
        label = n.get('family', '???')
    elif n['kind']=='Source':
        label = n.get('title', '???')
    elif n['kind']=='Group':
        label = n.get('name', '???')
    elif n['kind']=='File':
        label = n.get('mime_type', '???')
    else:
        label = '???'
    return label

class HelpHandler(tornado.web.RequestHandler):
    def get(self):
        self.render("help.html")

class ReadFileHandler(tornado.web.StaticFileHandler):
    def initialize(self, g, **kwargs):
        self.g = g
        self.filesroot = Path(g.path).parent/"Files"
        super().initialize(**kwargs)

    def get_absolute_path(cls, dummy, fileuid):
        # retrieve path from DB as accepting paths on url is a security risk
        fn=cls.g.getuid(fileuid)
        #full_path = cls.filesroot/fn['path']
        uid = fn['uid']
        #full_path = cls.filesroot/uid[:2]/uid/fn['name']
        full_path = cls.g.filepath(fn)
        return full_path.as_posix()
