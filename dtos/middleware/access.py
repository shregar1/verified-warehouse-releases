"""Explicit grants for an agent. Unknown actions always fail closed.

Import AccessDTO from dtos.middleware.access.

Class:
    AccessDTO: Explicit grants for an agent. Unknown actions always fail closed.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.middleware.access import AccessDTO
    >>> from inspect import signature
    >>> 'action' in signature(AccessDTO.can).parameters
    True
"""

from pydantic import ConfigDict

from dtos.middleware.abstraction import IMiddlewareDTO


class AccessDTO(IMiddlewareDTO):
    """Explicit grants for an agent. Unknown actions always fail closed.

    Attributes:
        model_config (ConfigDict): Pydantic settings applied when validating and serializing this model.
        read (bool): Read.
        write (bool): Write.
        delete (bool): Delete.

    Methods:
        can(action) (bool): Return can for AccessDTO.

    Example:
        >>> from dtos.middleware.access import AccessDTO
        >>> from inspect import signature
        >>> 'action' in signature(AccessDTO.can).parameters
        True
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    read: bool
    write: bool
    delete: bool

    def can(self, action: str) -> bool:
        """Return can for AccessDTO.

        Args:
            action (str): Action.

        Returns:
            bool: Whether the can check succeeds.

        Raises:
            None.
        """
        return {"read": self.read, "write": self.write, "delete": self.delete}.get(
            action, False
        )
