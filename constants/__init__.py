"""Expose the public interface of constants.

Import shared names from constants and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for constants.
    model.py: Define the supported values for model.
    request_headers.py: HTTP correlation fields. Never put rejected input into state, logs or responses.

Example:
    >>> from constants import IConstant
    >>> IConstant is not None
    True
"""

from constants.abstraction import IConstant

__all__ = ["IConstant"]
