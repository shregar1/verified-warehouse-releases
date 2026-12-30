"""Expose the public interface of middlewares.request.

Import shared names from middlewares.request and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for middlewares.request.
    context.py: Bind validated correlation values before authentication or body parsing.

Example:
    >>> from middlewares.request import IRequestMiddleware
    >>> IRequestMiddleware is not None
    True
"""

from middlewares.request.abstraction import IRequestMiddleware

__all__ = ["IRequestMiddleware"]
