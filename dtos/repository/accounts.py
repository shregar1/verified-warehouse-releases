"""Storage contracts contain verifier material, never the password or bearer token.

Import InsertUser, PasswordRecord, InsertSession from dtos.repository.accounts.

Class:
    InsertUser: Describe the fields carried by InsertUser.
    PasswordRecord: Describe the fields carried by PasswordRecord.
    InsertSession: Describe the fields carried by InsertSession.
    SessionIdentity: Describe the fields carried by SessionIdentity.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.repository.accounts import InsertUser
    >>> 'username' in InsertUser.model_fields
    True
"""
from typing import Literal, NamedTuple

from pydantic import Field

from dtos.repository.abstraction import IRepositoryDTO


class InsertUser(IRepositoryDTO):
    """Describe the fields carried by InsertUser.

    Attributes:
        username (str): Account name used for lookup.
        role (Literal['reader', 'operator']): Access level assigned to the principal.
        salt (bytes): Salt.
        verifier (bytes): Verifier.

    Methods:
        None.

    Example:
        >>> from dtos.repository.accounts import InsertUser
        >>> 'username' in InsertUser.model_fields
        True
    """
    username: str
    role: Literal["reader", "operator"]
    salt: bytes = Field(repr=False, exclude=True)
    verifier: bytes = Field(repr=False, exclude=True)


class PasswordRecord(IRepositoryDTO):
    """Describe the fields carried by PasswordRecord.

    Attributes:
        user_id (int): Internal account identifier.
        salt (bytes): Salt.
        verifier (bytes): Verifier.

    Methods:
        None.

    Example:
        >>> from dtos.repository.accounts import PasswordRecord
        >>> 'user_id' in PasswordRecord.model_fields
        True
    """
    user_id: int
    salt: bytes = Field(repr=False, exclude=True)
    verifier: bytes = Field(repr=False, exclude=True)


class InsertSession(IRepositoryDTO):
    """Describe the fields carried by InsertSession.

    Attributes:
        digest (bytes): Digest.
        user_id (int): Internal account identifier.
        issued_at (int): Time the record was issued.
        expires_at (int): Time the record was expires.

    Methods:
        None.

    Example:
        >>> from dtos.repository.accounts import InsertSession
        >>> 'digest' in InsertSession.model_fields
        True
    """
    digest: bytes = Field(repr=False, exclude=True)
    user_id: int
    issued_at: int
    expires_at: int


class SessionIdentity(NamedTuple):
    """Describe the fields carried by SessionIdentity.

    Attributes:
        username (str): Account name used for lookup.
        role (str): Access level assigned to the principal.
        user_id (int): Internal account identifier.
        user_urn (str): Stable identifier of the authenticated user.
        user_type_id (int): Foreign key identifying the account type.

    Methods:
        None.

    Example:
        >>> from dtos.repository.accounts import SessionIdentity
        >>> 'username' in SessionIdentity._fields
        True
    """
    username: str
    role: str
    user_id: int
    user_urn: str
    user_type_id: int
