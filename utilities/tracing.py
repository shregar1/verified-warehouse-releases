"""Compatibility entry points for traced operations with static names."""

import logging

from abstractions.abstraction import (
    ILayer,
    actor,
    reference_urn,
    request_fields,
    request_id,
)
from utilities.log_identity import log_identity


class RequestFilter(logging.Filter):
    def filter(self, record):
        record.request_id = record.urn = getattr(record, "urn", request_id.get())
        record.reference_id = record.reference_urn = getattr(record, "reference_id", reference_urn.get()) or "-"
        for field in ("idempotency_key", "device_fingerprint"):
            setattr(record, field, getattr(record, field, None) or log_identity(field, request_fields.get().get(field)))
        for field in ("user_id", "user_urn", "user_type_id"):
            setattr(record, field, getattr(record, field, None) or getattr(actor.get(),field,None) or "-")
        return True


def stage(logger, operation):
    return ILayer.step(logger.name, operation)
