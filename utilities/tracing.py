"""Compatibility entry points for traced operations with static names."""

import logging

from abstractions.abstraction import ILayer, actor, request_id


class RequestFilter(logging.Filter):
    def filter(self, record):
        record.request_id = record.urn = getattr(record, "urn", request_id.get())
        for field in ("user_id", "user_urn", "user_type_id"):
            setattr(record, field, getattr(record, field, None) or getattr(actor.get(),field,None) or "-")
        return True


def stage(logger, operation):
    return ILayer.step(logger.name, operation)
