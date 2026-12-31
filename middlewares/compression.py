"""Negotiate HTTP compression for eligible buffered read responses.

Install CompressionMiddleware with the application's payload compression utility.

Class:
    CompressionMiddleware: Select an encoding without buffering streams or rewriting protected responses.

Method:
    None.

Var:
    None.

Example:
    >>> from middlewares.compression import CompressionMiddleware
    >>> callable(CompressionMiddleware)
    True
"""

from time import perf_counter
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from dependencies.utility import UtilityDependency
from middlewares.abstraction import IMiddleware
from utilities.performance import record_compression


class CompressionMiddleware(IMiddleware):
    """Compress a complete response only when the client accepts its encoding.

    Attributes:
        app (ASGIApp): Downstream application.
        compressor (Any): Configured utility with a stable list of server codecs.

    Methods:
        None.

    Example:
        >>> from middlewares.compression import CompressionMiddleware
        >>> callable(CompressionMiddleware)
        True
    """

    def __init__(self, app: ASGIApp, *, compressor: Any = None) -> None:
        """Bind the provider supplied by the middleware factory.

        Args:
            app (ASGIApp): Downstream application.
            compressor (Any): Application-specific compression policy.

        Returns:
            None.

        Raises:
            ValueError: An enabled codec is unavailable.
        """
        self.app = app
        self.compressor = compressor or UtilityDependency("payload_compression")()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Delay eligible response headers until the first body frame.

        Args:
            scope (Scope): Request metadata.
            receive (Receive): Downstream request reader.
            send (Send): Upstream response writer.

        Returns:
            None.

        Raises:
            None.
        """
        path = scope.get("path", "")
        if (
            scope["type"] != "http"
            or scope["method"] != "GET"
            or not self.compressor.providers
            or (path not in ("/products", "/release", "/_bench/payload") and not path.startswith("/products/"))
        ):
            await self.app(scope, receive, send)
            return

        head: Message | None = None

        async def compressed_send(message: Message) -> None:
            """Forward streaming responses immediately and negotiate one-shot bodies.

            Args:
                message (Message): Next ASGI event.

            Returns:
                None.

            Raises:
                None.
            """
            nonlocal head
            if message["type"] == "http.response.start" and self._is_compressible(
                message["status"], Headers(raw=message.get("headers", []))
            ):
                head = {**message, "headers": list(message.get("headers", []))}
                return
            if head is not None:
                start, head = head, None
                if message["type"] == "http.response.body" and not message.get("more_body", False):
                    message = await self._compress(scope, start, message)
                await send(start)
            await send(message)

        await self.app(scope, receive, compressed_send)

    @staticmethod
    def _is_compressible(status: int, headers: Headers) -> bool:
        """Exclude encoded, sensitive, partial and streaming representations.

        Args:
            status (int): HTTP response status.
            headers (Headers): Downstream response headers.

        Returns:
            bool: Whether the response can participate in negotiation.

        Raises:
            None.
        """
        kind = headers.get("content-type", "").partition(";")[0].strip().lower()
        return (
            status == 200
            and "content-encoding" not in headers
            and "set-cookie" not in headers
            and "content-range" not in headers
            and "content-digest" not in headers
            and "content-md5" not in headers
            and not any("no-transform" in value.lower() for value in headers.getlist("cache-control"))
            and kind.endswith(("/json", "+json"))
        )

    async def _compress(self, scope: Scope, head: Message, message: Message) -> Message:
        """Negotiate the representation and update its length and validator.

        Args:
            scope (Scope): Request metadata.
            head (Message): Pending response start.
            message (Message): Single body event.

        Returns:
            Message: Original or encoded body, or an empty 406 if no coding is acceptable.

        Raises:
            None.
        """
        headers = MutableHeaders(raw=head["headers"])
        vary = {name.strip().lower() for field in headers.getlist("vary") for name in field.split(",")}
        if "*" not in vary and "accept-encoding" not in vary:
            headers.append("vary", "Accept-Encoding")
        accept = Headers(scope=scope).getlist("accept-encoding")
        if not accept:
            return message
        providers = self.compressor.providers
        encoding, identity = self.compressor.negotiate(accept, tuple(providers))
        if encoding is None:
            if identity:
                return message
            head["status"] = 406
            for key in ("content-type", "etag"):
                if key in headers:
                    del headers[key]
            headers["content-length"] = "0"
            return {**message, "body": b""}
        body = message.get("body", b"")
        if identity and len(body) < self.compressor.minimum_bytes:
            return message
        started = perf_counter()
        encoded = await self.compressor.encode(encoding, body)
        keep = not identity or len(encoded) < len(body)
        record_compression(encoding, len(body), len(encoded) if keep else len(body), perf_counter() - started)
        if not keep:
            return message
        headers["content-encoding"] = encoding
        headers["content-length"] = str(len(encoded))
        etag = headers.get("etag")
        if etag and not etag.startswith("W/"):
            headers["etag"] = f"W/{etag}"
        return {**message, "body": encoded}
