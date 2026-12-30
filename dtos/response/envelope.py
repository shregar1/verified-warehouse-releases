from datetime import UTC, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import Field

from dtos.response.abstraction import IResponseDTO

T = TypeVar("T")


class Envelope(IResponseDTO, Generic[T]):
    transaction_urn: str = Field(alias="transactionUrn")
    reference_urn: str | None = Field(alias="referenceUrn")
    status: Literal["SUCCESS", "FAILED"]
    response_message: str = Field(alias="responseMessage")
    response_key: str = Field(alias="responseKey")
    data: T
    errors: list[dict[str, Any]] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
