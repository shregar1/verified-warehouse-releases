from abc import abstractmethod
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, model_validator

from abstractions.abstraction import ILayer


class DTOLayer(BaseModel, ILayer):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="wrap")
    @classmethod
    def validate_request(cls, data, handler):
        with cls.step(__name__, f"dto.{cls.__name__}"):
            return handler(data)

    @classmethod
    def build(cls, **kwargs: Any) -> Self:
        return cls(**kwargs)

    @property
    @abstractmethod
    def entity(self) -> str:
        pass
