"""Construct registered components using request-scoped dependencies.

Import FactoryLayer from abstractions.factory.

Class:
    FactoryLayer: Construct registered components using request-scoped dependencies.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.factory import FactoryLayer
    >>> FactoryLayer.__name__
    'FactoryLayer'
"""

from abstractions.abstraction import ILayer


class FactoryLayer(ILayer):
    """Construct registered components using request-scoped dependencies.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.factory import FactoryLayer
        >>> FactoryLayer.__name__
        'FactoryLayer'
    """
