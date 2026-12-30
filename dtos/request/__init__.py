"""Expose the public interface of dtos.request.

Import shared names from dtos.request and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for dtos.request.
    accounts.py: Define accounts request dtos types.
    refresh.py: Validate the list of products requested for a warehouse refresh.

Example:
    >>> from dtos.request import IRequestDTO
    >>> IRequestDTO is not None
    True
"""

from dtos.request.abstraction import IRequestDTO

__all__ = ["IRequestDTO"]
