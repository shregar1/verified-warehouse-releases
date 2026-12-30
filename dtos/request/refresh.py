from typing import Annotated

from pydantic import Field

from dtos.request.abstraction import IRequestDTO


class Refresh(IRequestDTO):  # a misspelled key would refresh nothing and answer 200
    products: list[Annotated[str, Field(max_length=64)]] = Field(default_factory=list, max_length=32)
