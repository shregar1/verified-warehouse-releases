"""Represent the stored fields of a identity record.

Import Identity from models.identity.

Class:
    Identity: Represent the stored fields of a identity record.

Method:
    None.

Var:
    None.

Example:
    >>> from models.identity import Identity
    >>> Identity.__name__
    'Identity'
"""

from dataclasses import dataclass

from models.abstraction import IModel


@dataclass(frozen=True)
class Identity(IModel):
    """Represent the stored fields of a identity record.

    Attributes:
        username (str | None): Account name used for lookup.
        role (str): Access level assigned to the principal.
        session (bytes | None): Session.
        external_expiry (int | None): External expiry.
        user_id (int | None): Internal account identifier.
        user_urn (str | None): Stable identifier of the authenticated user.
        user_type_id (int | None): Foreign key identifying the account type.

    Methods:
        None.

    Example:
        >>> from models.identity import Identity
        >>> Identity.__name__
        'Identity'
    """
    username: str | None
    role: str
    session: bytes | None = None
    external_expiry: int | None = None
    user_id: int | None = None
    user_urn: str | None = None
    user_type_id: int | None = None
