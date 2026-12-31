"""One inherited logging contract. Shared instances never store request state.

Extend ILayer when adding implementations to abstractions.

Class:
    ILayer: Define the shared layer contract.

Method:
    log_fields() (dict): Only expose URNs, the verified role and masked client values to log sinks.
    configure_layer_logging(*, direct_steps=False) (None): Route Loguru events into the existing private service log once at startup.

Var:
    request_id (ContextVar): Internal identifier for the current request.
    reference_urn (ContextVar): Correlation value supplied by the caller.
    request_fields (ContextVar): Request fields.
    actor (ContextVar): Principal performing the operation.
    LOG_FIELDS (tuple): Named value for log fields.

Example:
    >>> from abstractions.abstraction import ILayer
    >>> from inspect import signature
    >>> 'channel' in signature(ILayer.bound_logger).parameters
    True
"""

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
_direct_steps = False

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
    """Only expose URNs, the verified role and masked client values to log sinks.

    Args:
        None.

    Returns:
        dict: Log fields result.

    Raises:
        None.
    """
    fields = request_fields.get()
    context = fields.get("request_context")
    if context is None:
        from dependencies.utility import identity_masker

        log_identity = identity_masker()
        retry = log_identity("idempotency_key", fields.get("idempotency_key"))
        device = log_identity("device_fingerprint", fields.get("device_fingerprint"))
    else:
        retry = context.idempotency_key or "-"
        device = context.device_fingerprint
    return {
        "urn": request_id.get(),
        "reference_urn": reference_urn.get() or "-",
        "idempotency_key": retry,
        "device_fingerprint": device,
        "user_urn": getattr(context, "user_urn", None) or "-",
        "user_type_code": getattr(context, "user_type_code", None) or "-",
        "tenant_urn": getattr(context, "tenant_urn", None) or "-",
    }


def configure_layer_logging(*, direct_steps=False):
    """Route Loguru events into the existing private service log once at startup.

    Args:
        direct_steps (bool): Send stage records directly to the configured Python handlers.

    Returns:
        None.

    Raises:
        None.
    """
    global _bridge, _direct_steps
    _direct_steps = direct_steps
    if _bridge is not None:
        return

    def forward(message):
        """Forward abstraction.

        Args:
            message (Any): Message associated with the operation.

        Returns:
            None.

        Raises:
            None.
        """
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
    """Define the shared layer contract.

    Attributes:
        request_urn (Any): Correlation value assigned to this request.
        request_context (Any): Request context bound to the current execution.
        request_reference_id (Any): Identifier for the request reference.
        request_idempotency_key (Any): Read the optional retry key associated with this request.
        request_device_fingerprint (Any): Read the verified device identity associated with this request.
        logger (Any): Logger for events emitted by this module.

    Methods:
        bound_logger(channel) (Any): Attach the channel, parent operation and correlation fields to a logger.
        step(channel, operation, *, model=None) (Iterator): Record the start, outcome and elapsed time of a nested operation.

    Example:
        >>> from abstractions.abstraction import ILayer
        >>> from inspect import signature
        >>> 'channel' in signature(ILayer.bound_logger).parameters
        True
    """

    @property
    def request_urn(self):
        """Read the transaction URN bound to the current execution context.

        Args:
            None.

        Returns:
            Any: Request urn result for ILayer.

        Raises:
            None.
        """
        return request_id.get()

    @property
    def request_context(self):
        """Return the request context currently bound to this execution.

        Args:
            None.

        Returns:
            Any: Request context result for ILayer.

        Raises:
            None.
        """
        return request_fields.get().get("request_context")

    @property
    def request_reference_id(self):
        """Read the caller’s reference from the current request context.

        Args:
            None.

        Returns:
            Any: Request reference id result for ILayer.

        Raises:
            None.
        """
        return reference_urn.get()

    @property
    def request_idempotency_key(self):
        """Read the optional retry key associated with this request.

        Args:
            None.

        Returns:
            Any: Request idempotency key result for ILayer.

        Raises:
            None.
        """
        return request_fields.get().get("idempotency_key")

    @property
    def request_device_fingerprint(self):
        """Read the verified device identity associated with this request.

        Args:
            None.

        Returns:
            Any: Request device fingerprint result for ILayer.

        Raises:
            None.
        """
        return request_fields.get().get("device_fingerprint")

    @property
    def logger(self):
        """Bind the current request and component to the logger.

        Args:
            None.

        Returns:
            Any: Logger result for ILayer.

        Raises:
            None.
        """
        return self.bound_logger(type(self).__name__)

    @staticmethod
    def bound_logger(channel):
        """Attach the channel, parent operation and correlation fields to a logger.

        Args:
            channel (Any): Channel.

        Returns:
            Any: Bound logger result for ILayer.

        Raises:
            None.
        """
        return logger.bind(**log_fields(), parent=_parent.get(), channel=channel)

    @staticmethod
    @contextmanager
    def step(channel, operation, *, model=None):
        """Record the start, outcome and elapsed time of a nested operation.

        Args:
            channel (Any): Channel.
            operation (Any): Operation.
            model (type | None): Model type used to represent stored records.

        Returns:
            Iterator: Values yielded during step.

        Raises:
            None.
        """
        reset = request_id.set(uuid4().hex) if request_id.get() == "-" else None
        parent = _parent.get()
        token = _parent.set(operation)
        start = monotonic()
        outcome = "interrupted"
        detail = f" model={model}" if model is not None else ""

        def emit(level, message):
            """Emit abstraction.

            Args:
                level (Any): Level.
                message (Any): Message associated with the operation.

            Returns:
                None.

            Raises:
                None.
            """
            # logging.disable() explicitly governs both sinks. Without the
            # bridge, avoid constructing structured fields for disabled records.
            if logging.root.manager.disable >= level:
                return
            if _bridge is None or _direct_steps:
                # The service has a single Python sink. Build just one record per
                # trace instead of formatting through Loguru and then Python.
                sink = logging.getLogger(channel)
                if not sink.isEnabledFor(level):
                    return
                sink.log(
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
