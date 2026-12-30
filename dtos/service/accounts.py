"""Account commands and results independent of the HTTP request lifecycle."""

from typing import Literal

from pydantic import Field, SecretStr

from dtos.abstraction import IDTO


class Authenticate(IDTO):
    username: str
    password: SecretStr = Field(repr=False)


class Register(Authenticate):
    role: Literal["reader", "operator"]


class DeleteAccount(IDTO):
    target: str
    actor: str | None


class EndSession(IDTO):
    digest: bytes | None = Field(repr=False, exclude=True)
    external_expiry: int | None


class AccountProfile(IDTO):
    username: str | None
    role: Literal["reader", "operator"]


class IssuedToken(IDTO):
    token: SecretStr = Field(repr=False)
    lifetime: int
