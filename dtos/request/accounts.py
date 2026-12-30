from typing import Annotated, Literal

from pydantic import Field, SecretStr

from dtos.abstraction import IDTO

Username = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{2,63}$")]


class Credentials(IDTO):
    username: Username
    password: SecretStr = Field(min_length=12, max_length=128)


class NewUser(Credentials):
    role: Literal["reader", "operator"] = "reader"
