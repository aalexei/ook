from typing import Annotated
from fastapi import Depends, Request
from ..core.ook import OokGraph
from . import security

def get_graph(request: Request) -> OokGraph:
    '''
    The library graph opened when the app was created
    '''
    return request.app.state.G

Graph = Annotated[OokGraph, Depends(get_graph)]
CurrentUser = Annotated[str, Depends(security.current_user)]
