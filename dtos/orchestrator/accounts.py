"""Validated controller inputs. Project only the actor data needed by each use case.

Import LoginInput, CreateInput, RemoveInput from dtos.orchestrator.accounts.

Class:
    LoginInput: Describe the fields carried by LoginInput.
    CreateInput: Describe the fields carried by CreateInput.
    RemoveInput: Describe the fields carried by RemoveInput.
    ProfileInput: Describe the fields carried by ProfileInput.
    LogoutInput: Describe the fields carried by LogoutInput.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.orchestrator.accounts import LoginInput
    >>> 'username' in LoginInput.model_fields
    True
"""
from typing import Literal

from pydantic import Field, SecretStr

from dtos.orchestrator.abstraction import IOrchestratorDTO


class LoginInput(IOrchestratorDTO):
    """Describe the fields carried by LoginInput.

    Attributes:
        username (str): Account name used for lookup.
        password (SecretStr): Secret supplied for credential verification.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.accounts import LoginInput
        >>> 'username' in LoginInput.model_fields
        True
    """
    username: str
    password: SecretStr = Field(repr=False)


class CreateInput(LoginInput):
    """Describe the fields carried by CreateInput.

    Attributes:
        role (Literal['reader', 'operator']): Access level assigned to the principal.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.accounts import CreateInput
        >>> 'role' in CreateInput.model_fields
        True
    """
    role: Literal["reader", "operator"]


class RemoveInput(IOrchestratorDTO):
    """Describe the fields carried by RemoveInput.

    Attributes:
        username (str): Account name used for lookup.
        actor_username (str | None): Actor username.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.accounts import RemoveInput
        >>> 'username' in RemoveInput.model_fields
        True
    """
    username: str
    actor_username: str | None


class ProfileInput(IOrchestratorDTO):
    """Describe the fields carried by ProfileInput.

    Attributes:
        username (str | None): Account name used for lookup.
        role (Literal['reader', 'operator']): Access level assigned to the principal.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.accounts import ProfileInput
        >>> 'username' in ProfileInput.model_fields
        True
    """
    username: str | None
    role: Literal["reader", "operator"]


class LogoutInput(IOrchestratorDTO):
    """Describe the fields carried by LogoutInput.

    Attributes:
        session (bytes | None): Session.
        external_expiry (int | None): External expiry.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.accounts import LogoutInput
        >>> 'session' in LogoutInput.model_fields
        True
    """
    session: bytes | None = Field(repr=False, exclude=True)
    external_expiry: int | None
