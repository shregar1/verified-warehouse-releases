"""Expose the public interface of dtos.middleware.

Import shared names from dtos.middleware and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for dtos.middleware.
    access.py: Explicit grants for an agent. Unknown actions always fail closed.
    agent.py: Represent agent access data exchanged between layers.
    api.py: Describe the HTTP contract and access policy of one operation.
    api_definition.py: Validated snapshot of the operations enabled for one application.

Example:
    >>> from dtos.middleware import APIDefinitionDTO
    >>> APIDefinitionDTO is not None
    True
"""

from dtos.middleware.abstraction import IMiddlewareDTO
from dtos.middleware.access import AccessDTO
from dtos.middleware.agent import AgentAccessDTO
from dtos.middleware.api import APIDTO
from dtos.middleware.api_definition import APIDefinitionDTO

__all__ = [
    "APIDefinitionDTO",
    "AgentAccessDTO",
    "AccessDTO",
    "APIDTO",
    "IMiddlewareDTO",
]
