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
actor = ContextVar("actor", default=None)
_parent = ContextVar("parent_step", default="-")
_bridge = None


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
            extra={
                "urn": fields["urn"],
                "parent_step": fields["parent"],
                "user_id": fields["user_id"],
                "user_urn": fields["user_urn"],
                "user_type_id": fields["user_type_id"],
            },
        )

    try:
        logger.remove(0)
    except ValueError:
        pass
    _bridge = logger.add(
        forward, filter=lambda r: "channel" in r["extra"], diagnose=False, backtrace=False, format="{message}"
    )


class ILayer(ABC):
    @property
    def urn(self):
        return request_id.get()

    @property
    def logger(self):
        return self.bound_logger(type(self).__name__)

    @staticmethod
    def bound_logger(channel):
        identity = actor.get()
        return logger.bind(
            urn=request_id.get(),
            reference_urn=reference_urn.get(),
            user_id=getattr(identity, "user_id", None),
            user_urn=getattr(identity, "user_urn", None),
            user_type_id=getattr(identity, "user_type_id", None),
            parent=_parent.get(),
            channel=channel,
        )

    @staticmethod
    @contextmanager
    def step(channel, operation, *, model=None):
        reset = request_id.set(uuid4().hex) if request_id.get() == "-" else None
        parent = _parent.get()
        bound = ILayer.bound_logger(channel)
        token = _parent.set(operation)
        start = monotonic()
        outcome = "interrupted"
        detail = f" model={model}" if model is not None else ""

        def emit(level, message):
            if _bridge is None:
                # Library callers control their own logging configuration.
                logging.getLogger(channel).log(
                    level, message, extra={"urn": request_id.get(), "parent_step": parent}
                )
            else:
                bound.log(logging.getLevelName(level), message)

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
