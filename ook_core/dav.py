import xml.etree.ElementTree as ET
import time, datetime
import urllib
from . import ook

class DavNotFound(Exception):
    pass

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

    if len(path)>0 and path[-1][:1] == '.':
        raise DavNotFound()

    if len(path) == 0:
        c = DBase(G)
    elif path[0]=='Groups' and len(path)==1:
        c = DGroups(G, path)
    elif path[0]=='Groups' and len(path)==2:
        c = DGroup(G, path)
    elif path[0]=='Groups' and len(path)==3:
        c = DFile(G, path)
    else:
        raise DavNotFound()

    multi_status = c.multistatus(depth, props)
    multi_status.set('xmlns:D', "DAV:")
    xml_string = ET.tostring(multi_status, encoding='utf8')
    return xml_string

def getFileNode(G, path):
    fnode = None

    last = path[-1]
    # MacOs tries to get a bunch of files starting with "._" we'll have none of it.
    if last[:1] == '.':
        return None

    # get file uid
    bits = last.split()
    bits2 = bits[-1].split('.')
    uid = bits2[0]
    fnode = G.getuid(uid)
    if fnode is None or fnode['kind'] != 'File':
        raise DavNotFound()
    #breakpoint()
    # replace parsing with Path ? or urllib
    return fnode


def lockParse(xml):

    ns = {'D': 'DAV:'}
    root = ET.fromstring(body)

    lock = {
        'owner': root.find('./D:owner/D:href', ns).text,
        'type': root.find('./D:locktype', ns)[0].tag[len('{DAV:}'):],
        'scope': root.find('./D:lockscope', ns)[0].tag[len('{DAV:}'):],
    }

    breakpoint()
    # lockid = str(uuid.uuid1())

    return lock

class DBase:
    def __init__(self, G, path=[], extra={}):
        self.G = G
        self.path = path
        if len(path) == 0:
            name = '/'
        else:
            name = path[-1]
        self.props = {
            'D:creationdate':'2024-01-01T00:00Z',
            # 'D:displayname':name,
            'D:resourcetype':ET.Element('D:collection'),
        }

    def getChildren(self):
        return [DGroups(self.G, ['Groups'])]

    def response(self, props):
        '''
        Return response xml for prop
        props is either 'allprop', 'propname', or list of requested props
        '''
        r = ET.Element('D:response')

        h = ET.SubElement(r, 'D:href')
        path = self.path.copy()
        h.text = '/'+'/'.join(path)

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
        if depth == '1':
            # Add Children responses
            for c in self.getChildren():
                m.append(c.response(requested_props))
        return m


class DGroups(DBase):
    def getChildren(self):
        children = []
        for c in self.G.fetch('(n:Group)'):
            path = self.path.copy()
            path.append(f"{c['name']}")
            children.append(DGroup(self.G, path=path, extra={'gnode':c}))
        return children

class DGroup(DGroups):
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'gnode' in extra:
            gnode = extra['gnode']
        else:
            gname = path[-1]
            gnode = G.fetch('(n:Group)', WHERE='n.data.name = :name', name=gname).one
            if gnode is None:
                raise DavNotFound()

        self.gnode = gnode

        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(gnode['ctime'])),
            'D:getlastmodified':time.strftime('%a, %d %b %Y %H:%M:%S GMT',time.gmtime(gnode['mtime'])),
            'D:displayname':gnode['name'],
            'D:resourcetype':ET.Element('D:collection'),
        }

    def getChildren(self):
        # These will be files
        # Handle anotated/original division invisibly
        # Works only if there is at most 1 annotated version per file
        children = []
        for dnode in self.gnode.inN('n.kind = "Document"'):
            files = []
            for fnode in dnode.outN('n.kind="File"'):
                # annotated = f.outE('e.kind = "Annotated"')
                # if len(annotated)>0:
                #     for a in annotated:
                #         files.append(a.end)
                # else:
                files.append(fnode)
            for fnode in files:
                # fnode['_citekey'] = dnode['citekey']
                path = self.path.copy()
                path.append(f"{dnode['citekey']} {fnode['uid']}{fnode['ext']}")
                children.append(DFile(self.G, path=path, extra={'fnode':fnode, 'dnode':dnode}))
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

        name = self.path[-1]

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
        anode = fnode.outE('e.kind = "Annotated"').one
        if anode is None:
            anode = fnode

        # ts=datetime.datetime(year, month, day, tzinfo=datetime.timezone.utc)

        # TODO generalise to a list of lockentries (can have multiple responses)
        lockentry = ET.Element('D:lockentry')
        lockscope = ET.SubElement(lockentry, 'D:lockscope')
        ET.SubElement(lockscope, 'D:exclusive')
        locktype = ET.SubElement(lockentry, 'D:locktype')
        ET.SubElement(locktype, 'D:write')

        # TODO fix this bug, all files should have a size property
        size = anode.get('size', fnode.get('size', 100))
        mime = anode.get('mime_type', fnode.get('mime_type', ''))


        self.props = {
            # 'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(fnode['ctime'])),
            'D:creationdate':f'{year}-{month}-{day}T00:00:01Z',
            # 'D:getlastmodified':f'{year}-{month}-{day}T00:00:01Z',
            # 'D:getlastmodified':ts.strftime('%a, %d %b %Y %H:%M:%S GMT'),
            'D:getlastmodified':time.strftime('%a, %d %b %Y %H:%M:%S GMT',time.gmtime(anode['mtime'])),
            'D:getcontentlength':str(size),
            'D:displayname':name,
            'D:resourcetype':mime,
            'D:supportedlock':lockentry,
            'D:lockdiscovery':'',
        }
    def getChildren(self):
        return []
