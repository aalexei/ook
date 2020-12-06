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
                'color':'white',
                'width':5,
                'font-size':4}},

    {'selector': 'node',
        'style': {'content': 'data(label)', 'font-size':4,
                'width':'40px',
                'text-wrap':'wrap',
                'text-max-width':'30px',
                'text-outline-width': 1,
                'text-halign':'center',
                'text-valign':'center'}},

    {'selector': 'node[kind="Document"]',
        'style': {'shape': 'rectangle',
                  'background-color':'#D6EED6',
                  'text-outline-color':'#D6EED6',
                  }},

    {'selector': 'node[kind="Group"]',
        'style': {'shape': 'hexagon',
                  'background-color':'#92B3A6',
                  'text-outline-color':'#92B3A6',
                  }},

    {'selector': 'node[kind="Person"]',
        'style': {'shape': 'ellipse',
                  'background-color':'#90ABC3',
                  'text-outline-color':'#90ABC3',
                  }},

    {'selector': 'node[kind="Source"]',
        'style': {'shape': 'octagon',
                  'background-color':'#A3A4C2',
                  'text-outline-color':'#A3A4C2',
                  }},

    {'selector': 'node[kind="File"]',
        'style': {'background-color': '#eee',
                  'shape': 'diamond',
                  'text-outline-color':'#eee',
                  }},

    {'selector': 'node[kind="Missing"]',
        'style': {'background-color': '#ffcc99',
                  'shape': 'round-triangle',
                  'text-outline-color':'#ffcc99',
                  }},

    {'selector': 'node:selected',
        'style': {'background-color':'#f0eaaf',
                  'text-outline-color':'#f0eaaf',
                  }},

    {'selector': 'edge:selected',
        'style': {'line-color':'#f0eaaf',
                  'target-arrow-color': '#f0eaaf',
                  }},
]

def defaultNodeLabel(n):
    if n['kind']=='Document':
        label = n.get('title','???')
    elif n['kind']=='Person':
        label = n.get('family', '???')
    elif n['kind']=='Source':
        label = n.get('name', '???')
    elif n['kind']=='Group':
        label = n.get('name', '???')
    elif n['kind']=='File':
        label = n.get('mime_type', '???')
    elif n['kind']=='Missing':
        label = n.get('citekey', '???')
    else:
        label = '???'
    return label

def defaultEdgeLabel(e):

    if e['kind'] == "Author" and 'order' in e:
        label = "{kind} {order}".format(**e)
    else:
        label = e['kind']

    return label

def neighbouthooddata(basenodes):
    '''
    Collect data on graph neighbourhood for cytoscape
    '''

    # grab all the edges
    edges = basenodes.bothE()

    # union of edge nodes and original set
    nodes = basenodes | edges.start | edges.end

    # add annotated files
    for node in nodes:
        if node['kind']=="File":
            e = node.outE('e.kind = "Annotated"')
            edges |= e
            nodes |= e.start | e.end

    nodedata = []
    edgedata = []

    for n in nodes:
        ndata = {"id":n['uid'], 'kind':n['kind']}
        ndata['label'] = defaultNodeLabel(n)
        nodedata.append({'data':ndata})

    for e in edges:
        edata = {'id':e['uid'], 'kind':e['kind'], 'source':e['startuid'], 'target':e['enduid']}
        edata['label'] = defaultEdgeLabel(e)
        edgedata.append({'data':edata})


    elements = {"nodes":nodedata, "edges":edgedata}

    return elements

def runcommands(g, uids, commands):
    '''
    Add and remove groups from Document node. Could be extended to more commands?
    '''

    for uid in uids:
        node = g.getuid(uid)
        if node is None:
            continue
        currentgroups = node.outN('e.kind == "In"')
        for cmdgrp in commands:
            # Apply the commands in order
            cmd = cmdgrp[0]
            name = cmdgrp[1:]
            if cmd == '+':
                if name not in currentgroups.get('name'):
                    # Does the group exist?
                    grp = node.graph.fetch('(n:Group)',WHERE='n.data.name = :name',name=name).one
                    if grp is None:
                        grp = node.graph.Node('Group', name=name).save()
                    node.graph.Edge(node, 'In', grp).save()
                    currentgroups.append(grp)

            elif cmd == '-':
                if name in currentgroups.get('name'):
                    grp = currentgroups.filter_fnmatch(name=name).one
                    if grp is not None:
                        for e in node.graph.fetch('(n1) -[e:In]> (n2)', WHERE=['n1.uid == :n1','n2.uid == :n2'], n1=node['uid'], n2=grp['uid']):
                            e.delete()

            else:
                # just ignore invalid commands
                pass


class HelpHandler(tornado.web.RequestHandler):
    def get(self):
        self.render("help.html")

class ReadFileHandler(tornado.web.StaticFileHandler):
    def initialize(self, g, **kwargs):
        self.g = g
        super().initialize(**kwargs)

    def get_absolute_path(cls, dummy, fileuid):
        # retrieve path from DB as accepting paths on url is a security risk
        fn=cls.g.getuid(fileuid)
        full_path = cls.g.filepath(fn)
        return full_path.as_posix()

    def set_extra_headers(self, path):
        # Disable cache, to catch annotation etc
        self.set_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
