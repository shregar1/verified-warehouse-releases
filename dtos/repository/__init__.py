"""Expose the public interface of dtos.repository.

Import shared names from dtos.repository and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for dtos.repository.
    accounts.py: Storage contracts contain verifier material, never the password or bearer token.
    releases.py: Define releases repository dtos types.

Example:
    >>> from dtos.repository import IRepositoryDTO
    >>> IRepositoryDTO is not None
    True
"""

from dtos.repository.abstraction import IRepositoryDTO

__all__ = ["IRepositoryDTO"]
