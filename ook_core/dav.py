import xml.etree.ElementTree as ET
import time


class DBase:
    def __init__(self, G, path=[], url='http://example.com', extra={}):
        self.G = G
        self.path = path
        self.url = url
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
        path.insert(0, self.url)
        # h.text = '/'.join([self.url]+self.path)
        h.text = '/'.join(path)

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
            path.append(f"{c['name']}_{c['uid']}")
            children.append(DGroup(self.G, path=path, url=self.url, extra={'gnode':c}))
        return children

class DGroup(DGroups):
    def __init__(self, G, path, url='http://example.com', extra={}):
        print(path)
        self.G = G
        self.path = path
        self.url = url
        if 'gnode' in extra:
            gnode = extra['gnode']
        else:
            name,uid = path[-1].split('_')
            gnode = G.getuid(uid)
        # if isinstance(gnode, str):
        #     gnode = G.fetch('(n:Group)', WHERE='n.data.name = :name', name=gnode).one
        print(gnode)
        self.gnode = gnode
        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(gnode['ctime'])),
            'D:displayname':self.path[-1],
            'D:resourcetype':ET.Element('D:collection'),
        }
    def getChildren(self):
        children = []
        for c in self.gnode.inN('n.kind = "Document"'):
            path = self.path.copy()
            path.append(f"{c['citekey']}_{c['uid']}")
            children.append(DFile(self.G, path=path, url=self.url, extra={'fnode':c}))
        return children

class DFile(DBase):
    def __init__(self, G, path, url='http://example.com', extra={}):
        self.G = G
        self.path = path
        self.url = url
        if 'fnode' in extra:
            fnode = extra['fnode']
        else:
            name,uid = path[-1].split('_')
            fnode = G.getuid(uid)

        self.fnode = fnode
        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(fnode['ctime'])),
            'D:displayname':self.path[-1],
            # 'D:resourcetype':fnode['mime_type'],
            'D:resourcetype':'mime_type',
        }
    def getChildren(self):
        return []

    def response(self, props):
        r = ET.Element('D:response')
        h = ET.SubElement(r, 'D:href')

        path = self.path.copy()
        path.insert(0, self.url)
        h.text = '/'.join(path)
        return r
