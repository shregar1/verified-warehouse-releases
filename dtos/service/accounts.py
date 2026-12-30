"""Account commands and results independent of the HTTP request lifecycle.

Import Authenticate, Register, DeleteAccount from dtos.service.accounts.

Class:
    Authenticate: Describe the fields carried by Authenticate.
    Register: Describe the fields carried by Register.
    DeleteAccount: Describe the fields carried by DeleteAccount.
    EndSession: Describe the fields carried by EndSession.
    AccountProfile: Describe the fields carried by AccountProfile.
    IssuedToken: Describe the fields carried by IssuedToken.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.service.accounts import Authenticate
    >>> 'username' in Authenticate.model_fields
    True
"""
from typing import Literal

from pydantic import Field, SecretStr

from dtos.service.abstraction import IServiceDTO


class Authenticate(IServiceDTO):
    """Describe the fields carried by Authenticate.

    Attributes:
        username (str): Account name used for lookup.
        password (SecretStr): Secret supplied for credential verification.

    Methods:
        None.

    Example:
        >>> from dtos.service.accounts import Authenticate
        >>> 'username' in Authenticate.model_fields
        True
    """
    username: str
    password: SecretStr = Field(repr=False)


class Register(Authenticate):
    """Describe the fields carried by Register.

    Attributes:
        role (Literal['reader', 'operator']): Access level assigned to the principal.

    Methods:
        None.

    Example:
        >>> from dtos.service.accounts import Register
        >>> 'role' in Register.model_fields
        True
    """
    role: Literal["reader", "operator"]


class DeleteAccount(IServiceDTO):
    """Describe the fields carried by DeleteAccount.

    Attributes:
        target (str): Target.
        actor (str | None): Principal performing the operation.

    Methods:
        None.

    Example:
        >>> from dtos.service.accounts import DeleteAccount
        >>> 'target' in DeleteAccount.model_fields
        True
    """
    target: str
    actor: str | None


class EndSession(IServiceDTO):
    """Describe the fields carried by EndSession.

    Attributes:
        digest (bytes | None): Digest.
        external_expiry (int | None): External expiry.

    Methods:
        None.

    Example:
        >>> from dtos.service.accounts import EndSession
        >>> 'digest' in EndSession.model_fields
        True
    """
    digest: bytes | None = Field(repr=False, exclude=True)
    external_expiry: int | None


class AccountProfile(IServiceDTO):
    """Describe the fields carried by AccountProfile.

    Attributes:
        username (str | None): Account name used for lookup.
        role (Literal['reader', 'operator']): Access level assigned to the principal.

    Methods:
        None.

    Example:
        >>> from dtos.service.accounts import AccountProfile
        >>> 'username' in AccountProfile.model_fields
        True
    """
    username: str | None
    role: Literal["reader", "operator"]


class IssuedToken(IServiceDTO):
    """Describe the fields carried by IssuedToken.

    Attributes:
        token (SecretStr): Token associated with the operation.
        lifetime (int): Lifetime.

    Methods:
        None.

    Example:
        >>> from dtos.service.accounts import IssuedToken
        >>> 'token' in IssuedToken.model_fields
        True
    """
    token: SecretStr = Field(repr=False)
    lifetime: int
