"""Validated controller inputs. Project only the actor data needed by each use case."""

from typing import Literal

from pydantic import Field, SecretStr

from dtos.abstraction import IDTO


class LoginInput(IDTO):
    username: str
    password: SecretStr = Field(repr=False)


class CreateInput(LoginInput):
    role: Literal["reader", "operator"]


class RemoveInput(IDTO):
    username: str
    actor_username: str | None


class ProfileInput(IDTO):
    username: str | None
    role: Literal["reader", "operator"]


class LogoutInput(IDTO):
    session: bytes | None = Field(repr=False, exclude=True)
    external_expiry: int | None
