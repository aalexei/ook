#!/usr/bin/env python3

from pathlib import Path
import importlib.util
import logging

# --------------------------------------------------------------------------
def collectEeks(basename, basepath):

    # TODO use config to find eeks

    p = Path(basepath).expanduser()
    files = p.glob('**/*.py')
    for f in files:
        #name = '.'.join( [basename]+ list(f.relative_to(p).parent.parts) )
        name = '.'.join( list(f.relative_to(p).parent.parts) )
        spec = importlib.util.spec_from_file_location(name, f.as_posix())
        foo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(foo)


# TODO write eek summary logging that gives what is loaded and the order

# --------------------------------------------------------------------------
class Eeks(type):
    '''
    Add the parameter metaclass = Eek in any class to make it a plugin
    '''

    def __init__(cls, name, bases, attrs):
        if not hasattr(cls, 'eeks'):
            # Called when the metaclass is first instantiated
            cls.eeks = []
        else:
            # Called when a plugin class is imported
            logging.info('importing eek %s', cls)
            cls.eeks.append(cls())

    def getEeks(eektype=None):

        matchingeeks = []
        for eek in Eek.eeks:
            if eektype is None or (eek.type == eektype):
                matchingeeks.append(eek)


        ## plugins get executed in alphabetical order, first by filename then by internal class
        matchingeeks.sort(key=lambda x: x.priority, reverse=True)

        return matchingeeks

# --------------------------------------------------------------------------
class Eek(object, metaclass=Eeks):

    type = "Default"
    priority = 1.0
