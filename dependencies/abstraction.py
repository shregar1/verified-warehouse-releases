"""Define the common interface for dependencies.

Extend IDependency when adding implementations to dependencies.

Class:
    IDependency: Define the shared dependency contract.

Method:
    None.

Var:
    None.

Example:
    >>> from dependencies.abstraction import IDependency
    >>> IDependency.__name__
    'IDependency'
"""

from abstractions.dependency import DependencyLayer


class IDependency(DependencyLayer):
    """Define the shared dependency contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from dependencies.abstraction import IDependency
        >>> IDependency.__name__
        'IDependency'
    """
