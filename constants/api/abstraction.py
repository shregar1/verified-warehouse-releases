"""Define the common interface for constants.api.

Extend IAPIConstant when adding implementations to constants.api.

Class:
    IAPIConstant: Shared API metadata.

Method:
    None.

Var:
    None.

Example:
    >>> from constants.api.abstraction import IAPIConstant
    >>> IAPIConstant.__name__
    'IAPIConstant'
"""

from constants.abstraction import IConstant


class IAPIConstant(IConstant):
    """Shared API metadata.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from constants.api.abstraction import IAPIConstant
        >>> IAPIConstant.__name__
        'IAPIConstant'
    """
