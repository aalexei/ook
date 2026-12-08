import xml.etree.ElementTree as ET
import time, datetime
import urllib
from ..core import ook
import re
import logging
import string
import urllib.parse

class DavNotFound(Exception):
    pass

class DavForbidden(Exception):
    pass

class DavError(Exception):
    pass

def rfc1123date(tstamp):
    return time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(tstamp))

MAXRECENTFILES=50

class DPath:
    '''
    Class to parse webdav paths
    '''
    def __init__(self, path_string=''):
        # Transform to list of strings
        self.path_string = path_string
        path = list(filter( lambda x:len(x)>0, path_string.split('/') ))
        self.path = path
        if len(path) == 0:
            self.name = 'dav'
        else:
            self.name = path[-1]

        # Dav spec allow for either fully qualified hrefs or relative starting with a "/"
        # See 8.3 of http://www.webdav.org/specs/rfc4918.html
        self.href = '/dav/'+'/'.join(path)

        self.dotfile = self.name.startswith('.')

        name_tmp = self.name
        if self.dotfile:
            name_tmp = self.name[1:]
        bits = name_tmp.split('.')
        if len(bits)==1:
            self.ext = ''
        else:
            self.ext = bits[-1]

        self.uid = None
        so = re.search(r'@([0-9A-Z]{4,25})@', self.name)
        if so:
            self.uid = so.group(1)

        # Dav spec requires href for collections end with '/'
        # Take anything with no . or uid as a collection
        if self.uid is None and self.ext == '' and self.href[-1] != '/':
            self.href += '/'

    def __len__(self):
        return len(self.path)
    def __getitem__(self, idx):
        if isinstance(idx, slice):
            return self.__class__(self.path[idx])
        else:
            return self.path[idx]
    def __truediv__(self, other):
        return DPath(self.path_string+'/'+other)
    def __repr__(self):
        return f"DPath({self.href})"


def propsRequestParse(xml):
    '''
    ElementTree expands all namespaces to "{uri}tag" format, for webdav these will be "{DAV:}tag"
    '''
    if len(xml)>0:
        root = ET.fromstring(xml)
    else:
        # An empty PROPFIND request body must be treated as if it were an 'allprop' request
        return 'allprop'

    if root.find('{DAV:}allprop') is not None:
        return 'allprop'
    elif root.find('{DAV:}propname') is not None:
        return 'propname'
    else:
        props = []
        for e in root.find('{DAV:}prop'):
            props.append(e.tag)
        return props

def propsResponse(G, path, depth, props):

    if path.dotfile:
        # Mac asks for a lot of hidden files, assumed to have been created
        # by various versions of Mac filesystem, all start with "."
        raise DavNotFound()

    if len(path) == 0:
        c = DBase(G)
    elif path[0]=='Groups' and len(path)==1:
        c = DGroups(G, path)
    elif path[0]=='Groups' and len(path)==2:
        c = DGroup(G, path)
    elif path[0]=='Groups' and len(path)==3:
        c = DFile(G, path)
    elif path[0]=='Spaces' and len(path)==1:
        c = DSpaces(G, path)
    elif path[0]=='Spaces' and len(path)==2:
        c = DSpace(G, path)
    elif path[0]=='Spaces' and len(path)==3:
        if len(path.ext) == 0:
            c = DBox(G, path)
        else:
            c = DFile(G, path)
    elif path[0]=='Spaces' and len(path)==4:
        c = DFile(G, path)
    elif path[0]=='Recent' and len(path)==1:
        c = DRecent(G, path)
    elif path[0]=='Created' and len(path)==1:
        c = DCreated(G, path)
    elif path[0]=='Modified' and len(path)==1:
        c = DModified(G, path)
    elif path[0] in ['Recent','Created','Modified'] and len(path)==2:
        c = DFile(G, path)
    elif path[0]=='Inbox' and len(path)==1:
        c = DInbox(G, path)
    else:
        raise DavNotFound()

    multi_status = c.multistatus(depth, props)
    # multi_status.set('xmlns:D', 'DAV:')
    # xml_string = ET.tostring(multi_status, encoding='UTF-8', method='xml', xml_declaration=True)
    xml_string = ET.tostring(multi_status, xml_declaration=True, encoding="unicode", default_namespace="DAV:")
    return xml_string

def getFileNode(G, path):
    fnode = None

    # MacOs tries to get a bunch of files starting with "._" we'll have none of it.
    if path.dotfile:
        raise DavNotFound()

    # Get file uid
    muid = path.uid
    if muid is None:
        raise DavNotFound()
    fnodes = G.getuidprefix(muid)
    if len(fnodes) !=1 or fnodes[0]['kind'] != 'File':
        raise DavNotFound()

    return fnodes[0]


def lockParse(xml):
    '''
    Parse a LOCK request body. An empty body is a lock refresh.
    '''
    lock = {'owner': '', 'type': '{DAV:}write', 'scope': '{DAV:}exclusive'}
    if not xml:
        return lock
    root = ET.fromstring(xml)

    # owner is usually an href, but may be plain text
    owner = root.find('./{DAV:}owner')
    if owner is not None:
        href = owner.find('./{DAV:}href')
        lock['owner'] = ((href.text if href is not None else owner.text) or '').strip()
    for key, tag in (('type', 'locktype'), ('scope', 'lockscope')):
        element = root.find(f'./{{DAV:}}{tag}')
        if element is not None and len(element):
            lock[key] = element[0].tag
    return lock

def cleanName(text):
    '''
    strip out characters like that are problemeatic in filenames
    '''
    punc = """ ()&+,-.;=[]^_{}~"""
    allowed = string.ascii_letters+string.digits+punc
    return ''.join(x for x in text if x in allowed)

def filenameWithUid(fnode, dnode):
    '''
    Generate a filename that embeds a uid prefix
    '''
    muid = fnode.graph.uidprefix(fnode['uid'])
    title = cleanName(dnode.get('title','___'))
    if len(title)>100:
        title = title[:100]+'...'
    name = f"{dnode['citekey']} {title} @{muid}@{fnode['ext']}"
    return name

class DBase:
    def __init__(self, G, path=DPath(), extra={}):
        self.G = G
        self.path = path
        # for the fake directories generate a fake etag
        self.props = {
            '{DAV:}creationdate':'2024-01-01T12:00Z',
            '{DAV:}getlastmodified':'Mon, 01 Jan 2024 12:00:00 GMT',
            '{DAV:}displayname':path.name,
            '{DAV:}getcontentlength':'0',
            '{DAV:}resourcetype':ET.Element('{DAV:}collection'),
            '{DAV:}getetag':f'"{path.name}"', # etags have to be quoted strings
        }

    def getChildren(self):
        return [DGroups(self.G, DPath('Inbox')),
                DGroups(self.G, DPath('Groups')),
                DSpaces(self.G, DPath('Spaces')),
                DRecent(self.G, DPath('Recent')),
                DModified(self.G, DPath('Modified')),
                DCreated(self.G, DPath('Created')),
                ]

    def response(self, props):
        '''
        Return response xml for prop
        props is either 'allprop', 'propname', or list of requested props
        '''
        r = ET.Element('{DAV:}response')

        h = ET.SubElement(r, '{DAV:}href')
        h.text = urllib.parse.quote(self.path.href)

        # Record if prop names requested
        propname = (props == '{DAV:}propname')

        allowed_props = set(self.props.keys())
        if props == 'allprop' or props == 'propname':
            props = allowed_props
        else:
            props = set(props)

        # Allowed props
        props_y = props.intersection(allowed_props)
        if len(props_y)>0:
            ps = ET.SubElement(r, '{DAV:}propstat')
            pr = ET.SubElement(ps, '{DAV:}prop')
            if propname:
                # Return just the propnames that are valid
                for prop in props_y:
                      ET.SubElement(pr, prop)
            else:
                for k,v in self.props.items():
                    if k in props:
                        ee = ET.SubElement(pr, k)
                        if isinstance(v, ET.Element):
                            ee.append(v)
                        else:
                            ee.text = v
            st = ET.SubElement(ps, '{DAV:}status')
            st.text = 'HTTP/1.1 200 OK'

        # Disallowed props
        props_n = props.difference(allowed_props)
        if len(props_n)>0:
            ps = ET.SubElement(r, '{DAV:}propstat')
            pr = ET.SubElement(ps, '{DAV:}prop')
            for prop in props_n:
                ET.SubElement(pr, prop)
            st = ET.SubElement(ps, '{DAV:}status')
            st.text = 'HTTP/1.1 404 Not Found'

        return r

    def multistatus(self, depth, requested_props):
        '''
        Generate multistatus response for this element and possibly children
        '''
        m = ET.Element('{DAV:}multistatus')
        # Add current element
        m.append(self.response(requested_props))
        if depth == '1':
            # Add Children responses
            for c in self.getChildren():
                m.append(c.response(requested_props))
        return m

class DGroups(DBase):
    def getChildren(self):
        children = []
        for c in self.G.fetch('(n:Group)'):
            children.append(DGroup(self.G, path=self.path/c['name'], extra={'node':c}))
        return children

class DGroup(DGroups):
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'node' in extra:
            node = extra['node']
        else:
            node = self.getWithName(path.name)
            if node is None:
                raise DavNotFound()

        self.node = node

        self.props = {
            '{DAV:}creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(node['ctime'])),
            '{DAV:}getlastmodified':rfc1123date(node['mtime']),
            '{DAV:}getcontentlength':'0',
            '{DAV:}displayname':node['name'],
            '{DAV:}resourcetype':ET.Element('{DAV:}collection'),
            '{DAV:}getetag':f'"{node["uid"]}-{node["mtime"]}"', # etags have to be quoted strings
        }

    def getWithName(self, name):
        return self.G.fetch('(n:Group)', WHERE='n.data.name = :name', name=name).one

    def getChildren(self):
        # These will be files
        # Handle anotated/original division invisibly
        # Works only if there is at most 1 annotated version per file
        children = []
        for dnode in self.node.inN('n.kind = "Document"'):
            for fnode in dnode.outN('n.kind="File"'):
                children.append(DFile(self.G, path=self.path/filenameWithUid(fnode, dnode), extra={'fnode':fnode, 'dnode':dnode}))
        return children

class DSpaces(DBase):
    '''
    List of Spaces
    '''
    def getChildren(self):
        children = []
        for c in self.G.fetch('(n:Space)'):
            children.append(DSpace(self.G, path=self.path/c['name'], extra={'node':c}))
        return children

class DSpace(DGroup):
    '''
    Contents of Space: either Files or Boxes
    '''
    def getWithName(self, name):
        return self.G.fetch('(n:Space)', WHERE='n.data.name = :name', name=name).one

    def getChildren(self):
        # These will be files and boxes
        children = []
        # Collect the box names in use
        boxuids = set()
        for uid,item in self.node.get('nodes',{}).items():
            if item['kind']!='Document':
                # Skip non document items in groups
                continue
            dnode = self.G.getuid(uid)
            if dnode is None:
                continue
            if 'box' in item:
                boxuids.add(item['box'])
                continue
            for fnode in dnode.outN('n.kind="File"'):
                children.append(DFile(self.G, path=self.path/filenameWithUid(fnode, dnode), extra={'fnode':fnode, 'dnode':dnode}))

        # Collect boxnames, they may be non-unique so bunch them together
        boxnames = set()
        boxes = self.node.get('boxes',{})
        for boxuid in boxuids:
            if boxuid in boxes:
                boxnames.add(boxes[boxuid]['name'])

        for boxname in boxnames:
            children.append(DBox(self.G, path=self.path/boxname, extra={'snode':self.node}))

        return children


class DBox(DBase):
    '''
    A group within a space. Content of Files
    '''
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'snode' in extra:
            snode = extra['snode']
        else:
            # snode = self.G.fetch('(n:Space)', WHERE='n.data.name = :name', name=self.path.parent.name).one
            snode = self.G.fetch('(n:Space)', WHERE='n.data.name = :name', name=self.path[-2]).one
            if snode is None:
                raise DavNotFound()

        self.snode = snode

        self.props = {
            '{DAV:}creationdate':'2024-01-01T00:00Z',
            '{DAV:}displayname':path.name,
            '{DAV:}resourcetype':ET.Element('{DAV:}collection'),
            '{DAV:}getlastmodified':rfc1123date(snode['mtime']),
            '{DAV:}getetag':f'"{snode["uid"]}-{snode["mtime"]}"', # etags have to be quoted strings
        }

    def getChildren(self):
        children = []

        boxes = self.snode.get('boxes',{})
        boxname = self.path.name

        for uid,item in self.snode.get('nodes',{}).items():
            if 'box' in item and item['box'] in boxes and boxes[item['box']]['name'] == boxname:
                dnode = self.G.getuid(uid)
                if dnode is not None and dnode['kind'] == 'Document':
                    # (Not everything in a box is a Document)
                    for fnode in dnode.outN('n.kind="File"'):
                        children.append(DFile(self.G, path=self.path/filenameWithUid(fnode, dnode), extra={'fnode':fnode, 'dnode':dnode}))

        return children

class DRecent(DBase):
    def getChildren(self):
        # These will be files
        # Handle anotated/original division invisibly
        # Works only if there is at most 1 annotated version per file
        children = []
        dnodes = self.G.fetch("(n:Document)", ORDER="json_extract(n.data,'$.date[0]') DESC", LIMIT=MAXRECENTFILES)

        for dnode in dnodes:
            for fnode in dnode.outN('n.kind="File"'):
                children.append(DFile(self.G, path=self.path/filenameWithUid(fnode, dnode), extra={'fnode':fnode, 'dnode':dnode}))
        return children

class DCreated(DBase):
    def getChildren(self):
        # These will be files
        # Handle anotated/original division invisibly
        # Works only if there is at most 1 annotated version per file
        children = []
        dnodes = self.G.fetch("(n:Document)", ORDER="n.data.ctime DESC", LIMIT=MAXRECENTFILES)

        for dnode in dnodes:
            for fnode in dnode.outN('n.kind="File"'):
                children.append(DFile(self.G, path=self.path/filenameWithUid(fnode, dnode), extra={'fnode':fnode, 'dnode':dnode}))
        return children

class DModified(DBase):
    def getChildren(self):
        # These will be files
        # Handle anotated/original division invisibly
        # Works only if there is at most 1 annotated version per file
        children = []
        dnodes = self.G.fetch("(n:Document)", ORDER="n.data.mtime DESC", LIMIT=MAXRECENTFILES)

        for dnode in dnodes:
            for fnode in dnode.outN('n.kind="File"'):
                children.append(DFile(self.G, path=self.path/filenameWithUid(fnode, dnode), extra={'fnode':fnode, 'dnode':dnode}))
        return children

class DInbox(DBase):
    def getChildren(self):
        return []

class DFile(DBase):
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'fnode' in extra:
            fnode = extra['fnode']
        else:
            fnode = getFileNode(G, path)

        if 'dnode' in extra:
            dnode = extra['dnode']
        else:
            dnode = ook.getDocumentParent(fnode)
            if dnode is None:
                raise DavNotFound()

        # name = self.path[-1]

        # Set creation time to actual paper or dnode creation time
        ct=time.gmtime(dnode['ctime'])
        year = ct[0]
        month = ct[1]
        day = ct[2]
        if 'date' in dnode:
            dl = dnode['date']
            year = dl[0]
            if len(dl)>1:
                month = dl[1]
            else:
                month = 1
            if len(dl)>2:
                day = dl[2]
            else:
                day = 1

        # set modification time and size from annotated node if present
        edge = fnode.outE('e.kind = "Annotated"').one
        if edge is None:
            anode = fnode
        else:
            anode = edge.end
        # size, times and hash are kept on the File node, so listings don't re-read files
        stats = {key: anode.get(key) for key in ('size', 'mtime', 'mime_type', 'blake2b')}
        if None in stats.values():
            ook.addFileStats(stats, G.filepath(anode))


        # TODO generalise to a list of lockentries (can have multiple responses)
        lockentry = ET.Element('{DAV:}lockentry')
        lockscope = ET.SubElement(lockentry, '{DAV:}lockscope')
        ET.SubElement(lockscope, '{DAV:}shared')
        locktype = ET.SubElement(lockentry, '{DAV:}locktype')
        ET.SubElement(locktype, '{DAV:}write')

        self.props = {
            # 'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(fnode['ctime'])),
            '{DAV:}creationdate':f'{year}-{month}-{day}T00:00:01Z',
            # 'D:getlastmodified':f'{year}-{month}-{day}T00:00:01Z',
            # 'D:getlastmodified':ts.strftime('%a, %d %b %Y %H:%M:%S GMT'),
            '{DAV:}getlastmodified':rfc1123date(stats['mtime']),
            '{DAV:}getcontentlength':str(stats['size']),
            '{DAV:}displayname':self.path.name,
            '{DAV:}resourcetype':None,
            '{DAV:}getcontenttype':stats['mime_type'],
            '{DAV:}supportedlock':lockentry,
            '{DAV:}lockdiscovery':'',
            '{DAV:}getetag':f'"{stats["blake2b"]}"', # etags have to be quoted strings
        }
    def getChildren(self):
        return []
