"""One inherited logging contract. Shared instances never store request state."""

import logging
from abc import ABC
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from uuid import uuid4

from loguru import logger

request_id = ContextVar("request_id", default="-")
reference_urn = ContextVar("reference_urn", default=None)
request_fields = ContextVar("request_fields", default={})
actor = ContextVar("actor", default=None)
_parent = ContextVar("parent_step", default="-")
_bridge = None

LOG_FIELDS = (
    "urn",
    "reference_urn",
    "idempotency_key",
    "device_fingerprint",
    "user_urn",
    "user_type_code",
    "tenant_urn",
)


def log_fields():
    """Only expose URNs, the verified role and masked client values to log sinks."""
    from dependencies.utility import identity_masker

    log_identity = identity_masker()
    fields = request_fields.get()
    context = fields.get("request_context")
    return {
        "urn": request_id.get(),
        "reference_urn": reference_urn.get() or "-",
        "idempotency_key": (context.idempotency_key or "-")
        if context
        else log_identity("idempotency_key", fields.get("idempotency_key")),
        "device_fingerprint": context.device_fingerprint
        if context
        else log_identity("device_fingerprint", fields.get("device_fingerprint")),
        "user_urn": getattr(context, "user_urn", None) or "-",
        "user_type_code": getattr(context, "user_type_code", None) or "-",
        "tenant_urn": getattr(context, "tenant_urn", None) or "-",
    }


def configure_layer_logging():
    """Route Loguru events into the existing private service log once at startup."""
    global _bridge
    if _bridge is not None:
        return

    def forward(message):
        record = message.record
        fields = record["extra"]
        logging.getLogger(fields["channel"]).log(
            record["level"].no,
            record["message"],
            extra={**{name: fields[name] for name in LOG_FIELDS}, "parent_step": fields["parent"]},
        )

    try:
        logger.remove(0)
    except ValueError:
        pass
    _bridge = logger.add(
        forward,
        filter=lambda r: "channel" in r["extra"],
        diagnose=False,
        backtrace=False,
        format="{message}",
    )


class ILayer(ABC):
    @property
    def request_urn(self):
        return request_id.get()

    @property
    def request_context(self):
        return request_fields.get().get("request_context")

    @property
    def request_reference_id(self):
        return reference_urn.get()

    @property
    def request_idempotency_key(self):
        return request_fields.get().get("idempotency_key")

    @property
    def request_device_fingerprint(self):
        return request_fields.get().get("device_fingerprint")

    @property
    def logger(self):
        return self.bound_logger(type(self).__name__)

    @staticmethod
    def bound_logger(channel):
        return logger.bind(**log_fields(), parent=_parent.get(), channel=channel)

    @staticmethod
    @contextmanager
    def step(channel, operation, *, model=None):
        reset = request_id.set(uuid4().hex) if request_id.get() == "-" else None
        parent = _parent.get()
        token = _parent.set(operation)
        start = monotonic()
        outcome = "interrupted"
        detail = f" model={model}" if model is not None else ""

        def emit(level, message):
            if _bridge is None:
                # Library callers control their own logging configuration.
                logging.getLogger(channel).log(
                    level, message, extra={**log_fields(), "parent_step": parent}
                )
            else:
                logger.bind(**log_fields(), parent=parent, channel=channel).log(
                    logging.getLevelName(level), message
                )

        try:
            emit(logging.INFO, f"stage={operation} event=starting parent={parent}{detail}")
            yield
            outcome = "ok"
        except Exception as error:
            outcome = type(error).__name__
            raise
        finally:
            try:
                elapsed = (monotonic() - start) * 1000
                emit(
                    logging.INFO if outcome == "ok" else logging.WARNING,
                    f"stage={operation} outcome={outcome} event=completed parent={parent} elapsed_ms={elapsed:.1f}{detail}",
                )
            finally:
                _parent.reset(token)
                if reset is not None:
                    request_id.reset(reset)
