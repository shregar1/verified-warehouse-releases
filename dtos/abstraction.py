"""Define the common interface for dtos.

Extend IDTO when adding implementations to dtos.

Class:
    IDTO: Define the shared DTO contract.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.abstraction import IDTO
    >>> isinstance(IDTO.entity, property)
    True
"""

from abstractions.dto import DTOLayer


class IDTO(DTOLayer):
    """Define the shared DTO contract.

    Attributes:
        entity (str): Name used to identify the component within its layer.

    Methods:
        None.

    Example:
        >>> from dtos.abstraction import IDTO
        >>> isinstance(IDTO.entity, property)
        True
    """

    @property
    def entity(self) -> str:
        """Return the name used to identify this component in its layer.

        Args:
            None.

        Returns:
            str: Layer entity name.

        Raises:
            None.
        """
        return type(self).__name__
