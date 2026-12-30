from enum import StrEnum

from abstractions.constant import ConstantEnumType
from constants.abstraction import IConstant


class Model(IConstant, StrEnum, metaclass=ConstantEnumType):
    IDENTITY = "identity"
    RECORD = "record"
    PRODUCT = "product"
    CANDIDATE = "candidate"
    RELEASE = "release"
