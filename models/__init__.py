"""Expose the public interface of models.

Import shared names from models and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for models.
    identity.py: Represent the stored fields of a identity record.
    product.py: Represent the stored fields of a product record.
    record.py: Storage-only fields. Request URNs belong to the trace, not to the row.
    release.py: Define release models types.

Example:
    >>> from models import IModel
    >>> IModel is not None
    True
"""

from models.abstraction import IModel

__all__ = ["IModel"]
