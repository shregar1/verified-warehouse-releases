"""Define the common interface for constants.api.definition.

Extend IDefinitionAPIConstant when adding implementations to constants.api.definition.

Class:
    IDefinitionAPIConstant: Named operations consumed by controllers and policy middleware.

Method:
    None.

Var:
    None.

Example:
    >>> from constants.api.definition.abstraction import IDefinitionAPIConstant
    >>> IDefinitionAPIConstant.__name__
    'IDefinitionAPIConstant'
"""

from constants.api.abstraction import IAPIConstant


class IDefinitionAPIConstant(IAPIConstant):
    """Named operations consumed by controllers and policy middleware.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from constants.api.definition.abstraction import IDefinitionAPIConstant
        >>> IDefinitionAPIConstant.__name__
        'IDefinitionAPIConstant'
    """
