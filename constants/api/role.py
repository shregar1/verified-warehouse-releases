"""Define the supported values for role.

Import Role from constants.api.role.

Class:
    Role: Define the supported values for role.

Method:
    None.

Var:
    None.

Example:
    >>> from constants.api.role import Role
    >>> Role.READER.value
    'reader'
"""

from enum import Enum

from abstractions.constant import ConstantEnumType
from constants.api.abstraction import IAPIConstant


class Role(IAPIConstant, Enum, metaclass=ConstantEnumType):
    """Define the supported values for role.

    Attributes:
        PUBLIC (str): Named value for public.
        READER (str): Named value for reader.
        OPERATOR (str): Named value for operator.

    Methods:
        None.

    Example:
        >>> from constants.api.role import Role
        >>> Role.READER.value
        'reader'
    """
    PUBLIC = "public"
    READER = "reader"
    OPERATOR = "operator"
