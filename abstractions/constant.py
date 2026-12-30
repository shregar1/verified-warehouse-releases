"""Define constant abstractions types.

Import ConstantLayer, ConstantEnumType from abstractions.constant.

Class:
    ConstantLayer: Provide named constants without storing request state.
    ConstantEnumType: Allow enum constants to inherit the abstract layer contract.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.constant import ConstantLayer
    >>> ConstantLayer.__name__
    'ConstantLayer'
"""

from abc import ABCMeta
from enum import EnumType

from abstractions.abstraction import ILayer


class ConstantLayer(ILayer):
    """Provide named constants without storing request state.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.constant import ConstantLayer
        >>> ConstantLayer.__name__
        'ConstantLayer'
    """


class ConstantEnumType(EnumType, ABCMeta):
    """Allow enum constants to inherit the abstract layer contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.constant import ConstantEnumType
        >>> ConstantEnumType.__name__
        'ConstantEnumType'
    """
