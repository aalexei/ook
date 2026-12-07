from typing import Annotated
from fastapi import Depends, Request
from ..core.ook import OokGraph
from ..core import spaces
from ..core.exceptions import UnauthorizedException
from ..storage.graphydb import Node
from . import security

def get_graph(request: Request) -> OokGraph:
    '''
    The library graph opened when the app was created
    '''
    return request.app.state.G

Graph = Annotated[OokGraph, Depends(get_graph)]
CurrentUser = Annotated[str, Depends(security.current_user)]

def get_user_node(G: Graph, username: CurrentUser) -> Node:
    '''
    The logged in user's User node
    '''
    user = G.getUser(username)
    if user is None:
        raise UnauthorizedException("You must be logged in")
    return user

UserNode = Annotated[Node, Depends(get_user_node)]

def get_space(spaceuid: str, G: Graph, user: UserNode) -> Node:
    '''
    The space in the path, provided it belongs to the logged in user
    '''
    return spaces.owned_space(G, user, spaceuid)

Space = Annotated[Node, Depends(get_space)]
