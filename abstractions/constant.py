from abc import ABCMeta
from enum import EnumType

from abstractions.abstraction import ILayer


class ConstantLayer(ILayer):
    """Provide named constants without storing request state."""


class ConstantEnumType(EnumType, ABCMeta):
    """Allow enum constants to inherit the abstract layer contract."""
