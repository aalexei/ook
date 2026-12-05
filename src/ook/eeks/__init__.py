#!/usr/bin/env python3

from pathlib import Path
import importlib.util
import logging
#import imp
import inspect
import sys

# --------------------------------------------------------------------------
def collectEeks(basepath):

    p = Path(basepath).expanduser()
    files = p.glob('**/*.py')
    for f in files:
        if f.name.startswith('_'):
            # skip package files such as __init__.py (this module)
            continue
        spec = importlib.util.spec_from_file_location('eeks', f.as_posix())
        foo = importlib.util.module_from_spec(spec)
        logging.debug("Examining eek file %s", Path(basepath)/spec.origin)
        spec.loader.exec_module(foo)

# --------------------------------------------------------------------------
def getEeks(eektype=None):

    matchingeeks = []
    for eek in Eek.eeks.values():
        if eektype is None or (eek.type == eektype):
            matchingeeks.append(eek)

    matchingeeks.sort(key=lambda x: x.priority, reverse=True)

    return matchingeeks

# --------------------------------------------------------------------------
def logLoadedEeks():

    types = set()
    eeks = getEeks()

    for e in eeks:
        types.add(e.type)

    logging.info("Loaded Eeks")
    for t in types:
        logging.info("'%s' Eeks:",t)
        for e in eeks:
            if t==e.type:
                logging.info("\t[{}] {}".format(e.priority,  e.__class__.__name__))


# --------------------------------------------------------------------------
def runEeks(eektype, *params, **attr):

    good = True
    errors = []
    data = {}
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>
    for e in getEeks(eektype):
        logging.debug('Running %s',str(e))
        try:
            out = e.run(*params, **attr)
            data.update(out)
        except:
            good = False
            err = "Failed to run Eek '{}': {}".format(repr(e), sys.exc_info()[1])
            errors.append(err)
    # <><><><><><><><><><><> eeks <><><><><><><><><><><><><><><>

    if good:
        return {'status':'ok', 'data':data}
    elif len(data)>0:
        return {'status':'partial', 'error':'; '.join(errors), 'data':data}
    else:
        return {'status':'error', 'error':'; '.join(errors)}

# --------------------------------------------------------------------------
class MetaEek(type):
    '''
    Add the parameter metaclass = MetaEek in any class to make it a plugin
    '''

    def __init__(cls, name, bases, attrs):
        if not hasattr(cls, 'eeks'):
            # Called when the metaclass is first instantiated
            cls.eeks = {}
        else:
            # Called when a plugin class is imported
            if cls.__name__ in cls.eeks:
                logging.warning("\tReplacing eek '%s'", cls.__name__)
            else:
                logging.info("\tAdding eek '%s'", cls.__name__)

            #cls.eeks.append(mod)
            cls.eeks[cls.__name__]=cls()

# --------------------------------------------------------------------------
class Eek(object, metaclass=MetaEek):
    '''
    Subclass this for any eeks
    '''
    type = "Default"
    priority = 1.0

    def __str__(self):
        return '{}<{}>'.format(self.__class__.__name__, self.type)
