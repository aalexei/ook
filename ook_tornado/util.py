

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

