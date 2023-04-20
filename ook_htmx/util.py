#!/usr/bin/env python3

import string

def defaultNodeLabel(n):
    '''
    Set the node labels
    '''
    if n['kind']=='Document':
        year = n.get('date',[0])[0]
        label = f"{year}\n{cleanTitle(n.get('title','???'))}"
    elif n['kind']=='Person':
        label = cleanTitle(n.get('family', '???'))
    elif n['kind']=='Source':
        label = n.get('name', '???')
    elif n['kind']=='Group':
        label = n.get('name', '???')
    elif n['kind']=='File':
        label = n.get('mime_type', '???')
    else:
        label = '???'

    return label

def cleanTitle(text):
    '''
    strip out characters like "\n"
    '''
    # the ' character causes problems in title for some reason
    # TODO maybe escape rather than filter? N.B html.escape removes spaces
    punc = """ !"#$%&()*+,-./:;<=>?@[\]^_`{|}~."""
    allowed = string.ascii_letters+string.digits+punc
    return ''.join(x for x in text if x in allowed)
