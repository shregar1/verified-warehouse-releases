"""Compatibility entry points for traced operations with static names."""

import logging

from abstractions.abstraction import ILayer, request_id


class RequestFilter(logging.Filter):
    def filter(self, record):
        record.request_id = record.urn = getattr(record, "urn", request_id.get())
        return True


def stage(logger, operation):
    return ILayer.step(logger.name, operation)
