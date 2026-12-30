"""Define accounts request dtos types.

Import Credentials, NewUser, Username from dtos.request.accounts.

Class:
    Credentials: Validate the username and secret supplied for authentication.
    NewUser: Validate a new account and restrict its assigned role.

Method:
    None.

Var:
    Username (Any): Username.

Example:
    >>> from dtos.request.accounts import Credentials
    >>> 'username' in Credentials.model_fields
    True
"""

from typing import Annotated, Literal

from pydantic import Field, SecretStr

from dtos.request.abstraction import IRequestDTO

Username = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{2,63}$")]


class Credentials(IRequestDTO):
    """Validate the username and secret supplied for authentication.

    Attributes:
        username (Username): Account name used for lookup.
        password (SecretStr): Secret supplied for credential verification.

    Methods:
        None.

    Example:
        >>> from dtos.request.accounts import Credentials
        >>> 'username' in Credentials.model_fields
        True
    """
    username: Username
    password: SecretStr = Field(min_length=12, max_length=128)


class NewUser(Credentials):
    """Validate a new account and restrict its assigned role.

    Attributes:
        role (Literal['reader', 'operator']): Access level assigned to the principal.

    Methods:
        None.

    Example:
        >>> from dtos.request.accounts import NewUser
        >>> 'role' in NewUser.model_fields
        True
    """
    role: Literal["reader", "operator"] = "reader"
