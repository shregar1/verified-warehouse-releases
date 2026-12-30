from typing import Self

from dependencies.utility import UtilityDependency
from dtos.middleware.request_context.abstraction import RequestContext


class PreRequestContext(RequestContext):
    @classmethod
    def from_verified(
        cls, urn: str, reference: str, device: str, idempotency_key: str | None = None
    ) -> Self:
        log_identity = UtilityDependency("log_identity").get()
        return cls(
            request_id=urn,
            urn=urn,
            reference_id=reference,
            reference_urn=reference,
            device_fingerprint=log_identity("device_fingerprint", device),
            idempotency_key=log_identity("idempotency_key", idempotency_key)
            if idempotency_key
            else None,
        )
