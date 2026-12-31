"""Direct TLS for the coordinator. Proxies never establish trust by header.

Import BoundedHTTPProtocol, tls_options, local_tls from configurations.transport.

Class:
    BoundedHTTPProtocol: Limit new HTTP connections without rejecting existing clients.

Method:
    tls_options(host) (dict): Validate the listener configuration and collect TLS options.
    local_tls() (Any | None): Use the system trust store or an explicit CA for the loopback origin.

Var:
    None.

Example:
    >>> from configurations.transport import tls_options
    >>> from inspect import signature
    >>> 'host' in signature(tls_options).parameters
    True
"""
import os
import ssl
from ipaddress import ip_address

from uvicorn.protocols.http.h11_impl import H11Protocol

from configurations.abstraction import IConfiguration


class BoundedHTTPProtocol(H11Protocol):
    """Enforce the worker socket budget at connection time on Uvicorn's event loop.

    Attributes:
        header_deadline (Any): Timer for an incomplete HTTP header block.
        retry_timer (Any): Time before resuming a throttled persistent connection.

    Methods:
        connection_made(transport) (None): Admit the socket or close only the new arrival.
        data_received(data) (None): Bound partial headers on persistent connections.
        on_response_complete() (None): Apply transport backpressure after a retryable rejection.
        connection_lost(exc) (None): Release the header timer and transport.

    Example:
        >>> from configurations.transport import BoundedHTTPProtocol
        >>> issubclass(BoundedHTTPProtocol, H11Protocol)
        True
    """

    def connection_made(self, transport):
        """Admit the socket or close only the new arrival.

        Args:
            transport (Transport): The newly accepted client connection.

        Returns:
            None.

        Raises:
            None.
        """
        super().connection_made(transport)
        # Uvicorn normally checks the entire open socket count on every request.
        # At saturation that rejects even clients already inside the limit. Consume
        # the setting once per socket instead. The application bounds active requests.
        ceiling = self.limit_concurrency
        self.limit_concurrency = None
        self.header_deadline = None
        self.retry_timer = None
        if ceiling is not None and len(self.connections) > ceiling:
            transport.close()
            return
        self.header_deadline = self.loop.call_later(10, self._expire_headers)

    def data_received(self, data):
        """Bound partial headers on persistent connections.

        Args:
            data (bytes): Newly received HTTP bytes.

        Returns:
            None.

        Raises:
            None.
        """
        super().data_received(data)
        if self.cycle is None:
            return
        if self.cycle.response_complete:
            # Uvicorn cancels the idle keep-alive timer on the first byte of
            # the next request. Further fragments must not extend the deadline.
            if self.header_deadline is None:
                self.header_deadline = self.loop.call_later(10, self._expire_headers)
        elif self.header_deadline is not None:
            self.header_deadline.cancel()
            self.header_deadline = None

    def on_response_complete(self):
        """Apply transport backpressure after a retryable rejection.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        # Uvicorn has written the entire response. A client ignoring Retry-After
        # should not monopolize the event loop with immediate retries. Hold only
        # this socket's next read, including any buffered pipeline, without a task
        # or a request slot. Continue to handle all other clients normally.
        if self.transport.is_closing() or not self.scope["state"].get("pause_retries"):
            return super().on_response_complete()
        self.flow.pause_reading()
        self.retry_timer = self.loop.call_later(1, self._resume_requests)

    def _resume_requests(self):
        """Let Uvicorn restart the keep-alive cycle and drain buffered requests.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.retry_timer = None
        super().on_response_complete()

    def _expire_headers(self):
        """Close an idle connection that has not completed its request headers.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        if self.scope is None or (self.cycle is not None and self.cycle.response_complete):
            self.transport.close()

    def connection_lost(self, exc):
        """Release the header timer and transport.

        Args:
            exc (Exception | None): Transport error, if the connection failed.

        Returns:
            None.

        Raises:
            None.
        """
        if self.header_deadline is not None:
            self.header_deadline.cancel()
        if self.retry_timer is not None:
            self.retry_timer.cancel()
            # Uvicorn normally counts this in on_response_complete().
            self.server_state.total_requests += 1
        super().connection_lost(exc)


@IConfiguration.step(__name__, "configuration.transport")
def tls_options(host):
    """Validate the listener configuration and collect TLS options.

    Args:
        host (str): Host.

    Returns:
        dict: Tls options result.

    Raises:
        ValueError: Set both WAREHOUSE_TLS_CERT and WAREHOUSE_TLS_KEY for TLS.
    """
    cert = os.getenv("WAREHOUSE_TLS_CERT")
    key = os.getenv("WAREHOUSE_TLS_KEY")
    try:
        local = ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if cert is None and key is None and local and os.getenv("WAREHOUSE_ENV") != "production":
        return {}
    if not cert or not key:
        raise ValueError("Set both WAREHOUSE_TLS_CERT and WAREHOUSE_TLS_KEY for TLS")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key, password=lambda: b"")
    return {"ssl_certfile": cert, "ssl_keyfile": key}


def local_tls():
    """Use the system trust store or an explicit CA for the loopback origin.

    Args:
        None.

    Returns:
        Any | None: Local tls result.

    Raises:
        None.
    """
    if not any(name in os.environ for name in ("WAREHOUSE_TLS_CERT", "WAREHOUSE_TLS_KEY", "WAREHOUSE_TLS_CA")) and os.getenv("WAREHOUSE_ENV") != "production":
        return None
    return ssl.create_default_context(cafile=os.getenv("WAREHOUSE_TLS_CA"))
