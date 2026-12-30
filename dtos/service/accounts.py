"""Account commands and results independent of the HTTP request lifecycle."""
from typing import Literal

from pydantic import Field, SecretStr

from dtos.service.abstraction import IServiceDTO


class Authenticate(IServiceDTO):
    username: str
    password: SecretStr = Field(repr=False)


class Register(Authenticate):
    role: Literal["reader", "operator"]


class DeleteAccount(IServiceDTO):
    target: str
    actor: str | None


class EndSession(IServiceDTO):
    digest: bytes | None = Field(repr=False, exclude=True)
    external_expiry: int | None


class AccountProfile(IServiceDTO):
    username: str | None
    role: Literal["reader", "operator"]


class IssuedToken(IServiceDTO):
    token: SecretStr = Field(repr=False)
    lifetime: int
