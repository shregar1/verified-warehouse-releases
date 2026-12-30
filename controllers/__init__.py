"""Expose the public interface of controllers.

Import shared names from controllers and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for controllers.
    responses.py: One response contract for controllers, early denials and framework errors.

Example:
    >>> from controllers import IController
    >>> IController is not None
    True
"""

from controllers.abstraction import IController

__all__ = ["IController"]
