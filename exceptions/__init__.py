"""Expose the public interface of exceptions.

Import shared names from exceptions and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for exceptions.
    warehouse.py: Compatibility imports for warehouse callers.

Example:
    >>> from exceptions import IException
    >>> IException is not None
    True
"""

from exceptions.abstraction import IException

__all__ = ["IException"]
