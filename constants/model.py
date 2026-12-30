"""Define the supported values for model.

Import Model from constants.model.

Class:
    Model: Define the supported values for model.

Method:
    None.

Var:
    None.

Example:
    >>> from constants.model import Model
    >>> hasattr(Model, "IDENTITY")
    True
"""

from enum import StrEnum

from abstractions.constant import ConstantEnumType
from constants.abstraction import IConstant


class Model(IConstant, StrEnum, metaclass=ConstantEnumType):
    """Define the supported values for model.

    Attributes:
        IDENTITY (str): Named value for identity.
        RECORD (str): Named value for record.
        PRODUCT (str): Named value for product.
        CANDIDATE (str): Named value for candidate.
        RELEASE (str): Named value for release.

    Methods:
        None.

    Example:
        >>> from constants.model import Model
        >>> hasattr(Model, "IDENTITY")
        True
    """
    IDENTITY = "identity"
    RECORD = "record"
    PRODUCT = "product"
    CANDIDATE = "candidate"
    RELEASE = "release"
