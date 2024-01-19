import xml.etree.ElementTree as ET
import time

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
        if len(path) == 0:
            c = DBase(G)
        elif path[0]=='Groups' and len(path)==1:
            c = DGroups(G, path)
        elif path[0]=='Groups' and len(path)==2:
            c = DGroup(G, path)
        else:
            c = None

        if c is not None:
            multi_status = c.multistatus(depth, props)
            multi_status.set('xmlns:D', "DAV:")
            xml_string = ET.tostring(multi_status, encoding='utf8')
            return xml_string
        else:
            return ""

def getFileNode(G, path):

    fnode = None

    last = path[-1]
    if last[:2] == '._':
        return None

    bits = last.split()
    bits2 = bits[-1].split('.')
    uid = bits2[0]
    fnode = G.getuid(uid)
    if fnode is not None and fnode['kind'] != 'File':
        fnode = None

    return fnode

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
            'D:displayname':name,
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

        # record if prop names requested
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
            st.text = 'HTTP/1.1 403 Forbidden'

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
            path.append(f"{c['name']} {c['uid']}")
            children.append(DGroup(self.G, path=path, extra={'gnode':c}))
        return children

class DGroup(DGroups):
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'gnode' in extra:
            gnode = extra['gnode']
        else:
            bits = path[-1].split()
            uid = bits[-1]
            gnode = G.getuid(uid)
        # if isinstance(gnode, str):
        #     gnode = G.fetch('(n:Group)', WHERE='n.data.name = :name', name=gnode).one
        self.gnode = gnode
        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(gnode['ctime'])),
            'D:getlastmodified':time.strftime('%a, %d %b %Y %H:%M:%S GMT',time.gmtime(gnode['mtime'])),
            'D:displayname':self.path[-1]+" group",
            'D:resourcetype':ET.Element('D:collection'),
        }
    def getChildren(self):
        children = []
        for c in self.gnode.inN('n.kind = "Document"'):
            files = []
            for f in c.outN('n.kind="File"'):
                annotated = f.outE('e.kind = "Annotated"')
                if len(annotated)>0:
                    for a in annotated:
                        files.append(a.end)
                else:
                    files.append(f)
            for f in files:
                f['_citekey'] = c['citekey']
                path = self.path.copy()
                path.append(f"{c['citekey']} {f['uid']}{f['ext']}")
                children.append(DFile(self.G, path=path, extra={'fnode':f}))
        return children

class DFile(DBase):
    def __init__(self, G, path, extra={}):
        self.G = G
        self.path = path
        if 'fnode' in extra:
            fnode = extra['fnode']
        else:
            bits = path[-1].split()
            bits2 = bits[-1].split('.')
            uid = bits2[0]
            fnode = G.getuid(uid)

        name = self.path[-1]#+fnode['ext']

        self.fnode = fnode
        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(fnode['ctime'])),
            'D:getlastmodified':time.strftime('%a, %d %b %Y %H:%M:%S GMT',time.gmtime(fnode['mtime'])),
            'D:getcontentlength':str(fnode['size']),
            'D:displayname':name,
            'D:resourcetype':fnode['mime_type'],
        }
    def getChildren(self):
        return []

