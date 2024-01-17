import xml.etree.ElementTree as ET
import time


class DBase:
    def __init__(self, G, name='', url='http://example.com', parents=[]):
        self.name = name
        self.parents = parents
        self.url = url
        self.G = G
        self.props = {
            'D:creationdate':'2024-01-01T00:00Z',
            'D:displayname':'/',
            'D:resourcetype':ET.Element('D:collection'),
        }

    def getChildren(self):
        return [DGroups(self.G, 'Groups')]

    def response(self, props):
        '''
        Return response xml for prop
        props is either 'allprop', 'propname', or list of requested props
        '''
        r = ET.Element('D:response')

        h = ET.SubElement(r, 'D:href')
        h.text = '/'.join([self.url]+self.parents+[self.name])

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
            children.append(DGroup(self.G, c, parents=[self.name]))
        return children

class DGroup(DGroups):
    def __init__(self, G, gnode, url='http://example.com', parents=[]):
        if isinstance(gnode, str):
            gnode = G.fetch('(n:Group)', WHERE='n.data.name = :name', name=gnode).one
        print(gnode)
        self.name = gnode['name']
        self.gnode = gnode
        self.parents = parents
        self.url = url
        self.G = G
        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(gnode['ctime'])),
            'D:displayname':self.name,
            'D:resourcetype':ET.Element('D:collection'),
        }
    def getChildren(self):
        children = []
        for c in self.gnode.inN('n.kind = "Document"'):
            children.append(DFile(self.G, c, parents=['Groups',self.name]))
        return children

class DFile(DBase):
    def __init__(self, G, fnode, url='http://example.com', parents=[]):
        self.name = f"{fnode['citekey']}_{fnode['uid']}"
        self.fnode = fnode
        self.parents = parents
        self.url = url
        self.G = G
        self.props = {
            'D:creationdate':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(fnode['ctime'])),
            'D:displayname':self.name,
            # 'D:resourcetype':fnode['mime_type'],
            'D:resourcetype':'mime_type',
        }
    def getChildren(self):
        return []

    def response(self, props):
        r = ET.Element('D:response')
        h = ET.SubElement(r, 'D:href')
        h.text = '/'.join([self.url]+self.parents+[self.name])
        return r
