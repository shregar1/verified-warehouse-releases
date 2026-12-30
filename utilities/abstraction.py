"""Define the common interface for utilities.

Extend IUtility when adding implementations to utilities.

Class:
    IUtility: Define the shared utility contract.

Method:
    None.

Var:
    None.

Example:
    >>> from utilities.abstraction import IUtility
    >>> IUtility.__name__
    'IUtility'
"""

from abstractions.utility import UtilityLayer


class IUtility(UtilityLayer):
    """Define the shared utility contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from utilities.abstraction import IUtility
        >>> IUtility.__name__
        'IUtility'
    """
