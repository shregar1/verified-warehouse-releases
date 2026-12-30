"""Expose the public interface of constants.api.

Import shared names from constants.api and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for constants.api.
    role.py: Define the supported values for role.

Example:
    >>> from constants.api import IAPIConstant
    >>> IAPIConstant is not None
    True
"""

from constants.api.abstraction import IAPIConstant

__all__ = ["IAPIConstant"]
