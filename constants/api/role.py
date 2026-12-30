from enum import Enum

from abstractions.constant import ConstantEnumType
from constants.api.abstraction import IAPIConstant


class Role(IAPIConstant, Enum, metaclass=ConstantEnumType):
    PUBLIC = "public"
    READER = "reader"
    OPERATOR = "operator"
