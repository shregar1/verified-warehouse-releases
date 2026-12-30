"""Access storage through the injected model.

Import RepositoryLayer from abstractions.repository.

Class:
    RepositoryLayer: Access storage through the injected model.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.repository import RepositoryLayer
    >>> RepositoryLayer.__name__
    'RepositoryLayer'
"""

from abstractions.abstraction import ILayer


class RepositoryLayer(ILayer):
    """Access storage through the injected model.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.repository import RepositoryLayer
        >>> RepositoryLayer.__name__
        'RepositoryLayer'
    """
