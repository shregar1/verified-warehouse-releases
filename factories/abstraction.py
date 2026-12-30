"""Define the common interface for factories.

Extend IFactory when adding implementations to factories.

Class:
    IFactory: Define the shared factory contract.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.abstraction import IFactory
    >>> IFactory.__name__
    'IFactory'
"""

from abstractions.factory import FactoryLayer


class IFactory(FactoryLayer):
    """Define the shared factory contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from factories.abstraction import IFactory
        >>> IFactory.__name__
        'IFactory'
    """
