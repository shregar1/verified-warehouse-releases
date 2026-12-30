"""Validated controller inputs. Project only the actor data needed by each use case."""
from typing import Literal

from pydantic import Field, SecretStr

from dtos.orchestrator.abstraction import IOrchestratorDTO


class LoginInput(IOrchestratorDTO):
    username: str
    password: SecretStr = Field(repr=False)


class CreateInput(LoginInput):
    role: Literal["reader", "operator"]


class RemoveInput(IOrchestratorDTO):
    username: str
    actor_username: str | None


class ProfileInput(IOrchestratorDTO):
    username: str | None
    role: Literal["reader", "operator"]


class LogoutInput(IOrchestratorDTO):
    session: bytes | None = Field(repr=False, exclude=True)
    external_expiry: int | None
