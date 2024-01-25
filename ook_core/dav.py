import xml.etree.ElementTree as ET
import time, datetime
import urllib
from . import ook
from pathlib import Path

class DavNotFound(Exception):
    pass

class DavForbidden(Exception):
    pass


def rfc1123date(tstamp):
    return time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(tstamp))


def propsRequestParse(xml):
    ns = {'D': 'DAV:'}
    root = ET.fromstring(xml)
    if root.find('D:allprop', ns) is not None:
        return 'allprop'
    elif root.find('D:propname', ns) is not None:
        return 'propname'
    else:
        props = []
        for e in root.find('D:prop', ns):
            # should only match {DAV:}tag format
            props.append('D:'+e.tag[len('{DAV:}'):])
        return props

def propsResponse(G, path, depth, props):

    if path.name.startswith("."):
    # if len(path)>0 and path[-1][:1] == '.':
    # if len(path.parts)>0 and path.stem[0] == '.'
        raise DavForbidden()

    # if len(path) == 0:
    if len(path.parts) == 0:
        c = DBase(G)
    elif path.parts[0]=='Groups' and len(path.parts)==1:
        c = DGroups(G, path)
    elif path.parts[0]=='Groups' and len(path.parts)==2:
        c = DGroup(G, path)
    elif path.parts[0]=='Groups' and len(path.parts)==3:
        c = DFile(G, path)
    elif path.parts[0]=='Spaces' and len(path.parts)==1:
        c = DSpaces(G, path)
    elif path.parts[0]=='Spaces' and len(path.parts)==2:
        c = DSpace(G, path)
    elif path.parts[0]=='Spaces' and len(path.parts)==3:
        if len(path.suffix) == 0:
            c = DBox(G, path)
        else:
            c = DFile(G, path)
    elif path.parts[0]=='Spaces' and len(path.parts)==4:
        c = DFile(G, path)
    else:
        # breakpoint()
        raise DavNotFound()

    multi_status = c.multistatus(depth, props)
    multi_status.set('xmlns:D', "DAV:")
    xml_string = ET.tostring(multi_status, encoding='utf8')
    return xml_string

def getFileNode(G, path):
    fnode = None

    # last = path[-1]
    # MacOs tries to get a bunch of files starting with "._" we'll have none of it.
    if path.name.startswith('.'):
        raise DavForbidden()

    # get file uid
    uid = path.stem.split()[-1].strip()
    # bits = last.split()
    # bits2 = bits[-1].split('.')
    # uid = bits2[0]
    fnode = G.getuid(uid)
    if fnode is None or fnode['kind'] != 'File':
        raise DavNotFound()
    #breakpoint()
    # replace parsing with Path ? or urllib
    return fnode


def lockParse(xml):

    ns = {'D': 'DAV:'}
    root = ET.fromstring(xml)

    lock = {
        'owner': root.find('./D:owner/D:href', ns).text,
        'type': root.find('./D:locktype', ns)[0].tag[len('{DAV:}'):],
        'scope': root.find('./D:lockscope', ns)[0].tag[len('{DAV:}'):],
    }

    # breakpoint()
    # lockid = str(uuid.uuid1())

    return lock

class DPath:
    '''
    Class to parse webdav paths
    '''
    def __init__(self, pathstr=''):
        # transform to list of strings
        path = list(filter( lambda x:len(x)>0, pathstr.split('/') ))
        self.path = path
        if len(path) == 0:
            self.name = ''
        else:
            self.name = path[-1]

        self.href = '/'+'/'.join(path)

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

        if self.name == '':
            self.name = '/'

    def __len__(self):
        return len(self.path)
    def __getitem__(self, idx):
        if isinstance(idx, slice):
            return self.__class__(self.path[idx])
        else:
            return self.path[idx]
    def __repr__(self):
        return f"DPath({self.href})"


class DBase:
    def __init__(self, G, path=Path(), extra={}):
        self.G = G
        self.path = path
        if len(path.name) == 0:
            name = '/'
        else:
            name = path.name
        self.props = {
            'D:creationdate':'2024-01-01T12:00Z',
            'D:displayname':name,
            'D:resourcetype':ET.Element('D:collection'),
        }

    def getChildren(self):
        return [DGroups(self.G, Path('Groups')), DSpaces(self.G, Path('Spaces'))]

    def response(self, props):
        '''
        Return response xml for prop
        props is either 'allprop', 'propname', or list of requested props
        '''
        r = ET.Element('D:response')

        h = ET.SubElement(r, 'D:href')
        # path = self.path.copy()
        if len(self.path.name) == 0:
            h.text = '/'
        else:
            h.text = '/'+str(self.path)

        # Record if prop names requested
        propname = (props == 'D:propname')

        allowed_props = set(self.props.keys())
        if props == 'allprop' or props == 'propname':
            props = allowed_props
        else:
            props = set(props)

        # Allowed props
        props_y = props.intersection(allowed_props)
        if len(props_y)>0:
            ps = ET.SubElement(r, 'D:propstat')
            pr = ET.SubElement(ps, 'D:prop')
            if propname:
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
            st = ET.SubElement(ps, 'D:status')
            st.text = 'HTTP/1.1 200 OK'

        # Disallowed props
        props_n = props.difference(allowed_props)
        if len(props_n)>0:
            ps = ET.SubElement(r, 'D:propstat')
            pr = ET.SubElement(ps, 'D:prop')
            for prop in props_n:
                ET.SubElement(pr, prop)
            st = ET.SubElement(ps, 'D:status')
            st.text = 'HTTP/1.1 404 Not Found'

        return r

    def multistatus(self, depth, requested_props):
        '''
        Generate multistatus response for this element and possibly children
        '''
        m = ET.Element('D:multistatus')
        # Add current element
        m.append(self.response(requested_props))
        print(self.path)
        if depth == '1':
            # Add Children responses
            for c in self.getChildren():
                print(c.path)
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
            # name = path.name
            # node = G.fetch('(n:Group)', WHERE='n.data.name = :name', name=name).one
            node = self.getWithName(path.name)
            if node is None:
                raise DavNotFound()

        self.node = node

        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(node['ctime'])),
            'D:getlastmodified':rfc1123date(node['mtime']),
            'D:displayname':node['name'],
            'D:resourcetype':ET.Element('D:collection'),
        }

    def getWithName(self, name):
        return self.G.fetch('(n:Group)', WHERE='n.data.name = :name', name=name).one

    def getChildren(self):
        # These will be files
        # Handle anotated/original division invisibly
        # Works only if there is at most 1 annotated version per file
        children = []
        for dnode in self.node.inN('n.kind = "Document"'):
            files = []
            for fnode in dnode.outN('n.kind="File"'):
                files.append(fnode)
            for fnode in files:
                name = f"{dnode['citekey']} {fnode['uid']}{fnode['ext']}"
                children.append(DFile(self.G, path=self.path/name, extra={'fnode':fnode, 'dnode':dnode}))
        return children

class DSpaces(DBase):
    def getChildren(self):
        children = []
        for c in self.G.fetch('(n:Space)'):
            children.append(DSpace(self.G, path=self.path/c['name'], extra={'node':c}))
        return children

class DSpace(DGroup):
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
            # files = []
            for fnode in dnode.outN('n.kind="File"'):
            #     files.append(fnode)
            # for fnode in files:
                name = f"{dnode['citekey']} {fnode['uid']}{fnode['ext']}"
                children.append(DFile(self.G, path=self.path/name, extra={'fnode':fnode, 'dnode':dnode}))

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
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'snode' in extra:
            snode = extra['snode']
        else:
            snode = self.G.fetch('(n:Space)', WHERE='n.data.name = :name', name=self.path.parent.name).one
            if snode is None:
                raise DavNotFound()

        self.snode = snode

        self.props = {
            'D:creationdate':'2024-01-01T00:00Z',
            'D:displayname':path.name,
            'D:resourcetype':ET.Element('D:collection'),
            'D:getlastmodified':rfc1123date(snode['mtime']),
        }

    def getChildren(self):
        children = []

        boxes = self.snode.get('boxes',{})
        boxname = self.path.name

        for uid,item in self.snode.get('nodes',{}).items():
            if 'box' in item and item['box'] in boxes and boxes[item['box']]['name'] == boxname:
                dnode = self.G.getuid(uid)
                if dnode is not None:
                    for fnode in dnode.outN('n.kind="File"'):
                        name = f"{dnode['citekey']} {fnode['uid']}{fnode['ext']}"
                        children.append(DFile(self.G, path=self.path/name, extra={'fnode':fnode, 'dnode':dnode}))

        return children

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
        apath = G.filepath(anode)
        stats = {}
        ook.addFileStats(stats, apath)


        # ts=datetime.datetime(year, month, day, tzinfo=datetime.timezone.utc)

        # TODO generalise to a list of lockentries (can have multiple responses)
        lockentry = ET.Element('D:lockentry')
        lockscope = ET.SubElement(lockentry, 'D:lockscope')
        ET.SubElement(lockscope, 'D:shared')
        locktype = ET.SubElement(lockentry, 'D:locktype')
        ET.SubElement(locktype, 'D:write')

        self.props = {
            # 'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(fnode['ctime'])),
            'D:creationdate':f'{year}-{month}-{day}T00:00:01Z',
            # 'D:getlastmodified':f'{year}-{month}-{day}T00:00:01Z',
            # 'D:getlastmodified':ts.strftime('%a, %d %b %Y %H:%M:%S GMT'),
            'D:getlastmodified':rfc1123date(stats['mtime']),
            # 'D:getcontentlength':str(size),
            'D:getcontentlength':str(stats['size']),
            'D:displayname':self.path.name,
            # 'D:resourcetype':mime,
            'D:resourcetype':stats['mime_type'],
            'D:supportedlock':lockentry,
            'D:lockdiscovery':'',
            'D:getetag':stats['blake2b'],
        }
    def getChildren(self):
        return []
