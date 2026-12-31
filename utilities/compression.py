"""Select HTTP response codecs at application startup.

Resolve PayloadCompressionUtility through UtilityDependency("payload_compression").

Class:
    PayloadCompressionUtility: Match client encoding preferences against the enabled codecs.

Method:
    gzip_encoder() (Callable): Configure deterministic Gzip compression.
    brotli_encoder() (Callable): Load Brotli when enabled.
    zstd_encoder() (Callable): Load standard or third-party Zstandard when enabled.

Var:
    None.

Example:
    >>> from utilities.compression import PayloadCompressionUtility
    >>> PayloadCompressionUtility.negotiate(["gzip"], ("gzip",))
    ('gzip', True)
"""

import asyncio
import gzip
import os
import re
from collections.abc import Callable
from functools import partial
from urllib.request import parse_http_list

from dependencies.utility import UtilityDependency
from utilities.abstraction import IUtility


def gzip_encoder() -> Callable:
    """Build a deterministic Gzip encoder.

    Args:
        None.

    Returns:
        Callable: Byte encoder with a fixed level and timestamp.

    Raises:
        None.
    """
    return partial(gzip.compress, compresslevel=6, mtime=0)


def brotli_encoder() -> Callable:
    """Load the configured Brotli encoder.

    Args:
        None.

    Returns:
        Callable: Byte encoder optimized for dynamic responses.

    Raises:
        ImportError: Brotli is unavailable.
    """
    import brotli

    return partial(brotli.compress, quality=4)


def zstd_encoder() -> Callable:
    """Use Python's Zstandard codec or the older runtime adapter.

    Args:
        None.

    Returns:
        Callable: Encoder for independent frames.

    Raises:
        ImportError: No Zstandard codec is available.
    """
    try:
        from compression import zstd
    except ImportError:
        import zstandard as zstd

    return partial(zstd.compress, level=3)


class PayloadCompressionUtility(IUtility):
    """Resolve only configured codecs and apply the client's quality weights.

    Attributes:
        providers (dict): Byte encoders in descending tie-break order.
        minimum_bytes (int): Minimum body length before enabling compression.

    Methods:
        negotiate(accept, order) (tuple[str | None, bool]): Choose a coding and check identity fallback.
        encode(name, body) (bytes): Offload large bodies to a worker thread.

    Example:
        >>> from utilities.compression import PayloadCompressionUtility
        >>> PayloadCompressionUtility("off").providers
        {}
    """

    def __init__(self, algorithms: str | None = None, minimum_bytes: int | None = None) -> None:
        """Resolve through the utility factory before the first request.

        Args:
            algorithms (str | None): Ordered codec allowlist, off or identity.
            minimum_bytes (int | None): Response size threshold. Defaults to 1 KiB.

        Returns:
            None.

        Raises:
            ValueError: Invalid setting or explicitly requested codec unavailable.
        """
        if algorithms is None:
            algorithms = os.getenv("HTTP_COMPRESSION")
        if minimum_bytes is None:
            minimum_bytes = int(os.getenv("HTTP_COMPRESSION_MIN_BYTES", "1024"))
        if type(minimum_bytes) is not int or minimum_bytes < 0:
            raise ValueError("HTTP_COMPRESSION_MIN_BYTES must be a non-negative integer")
        self.minimum_bytes = minimum_bytes
        names = ("br", "gzip") if algorithms is None else tuple(n.strip().lower() for n in algorithms.split(","))
        self.providers: dict[str, Callable] = {}
        if names in (("off",), ("identity",)):
            return
        keys = {"br": "brotli", "gzip": "gzip", "zstd": "zstd"}
        if len(names) != len(set(names)) or any(name not in keys for name in names):
            raise ValueError("HTTP_COMPRESSION requires off, identity or a unique ordered list of br,gzip,zstd")
        for name in names:
            try:
                self.providers[name] = UtilityDependency(keys[name])()
            except ImportError as error:
                if name == "br" and algorithms is None:
                    continue
                raise ValueError(f"HTTP_COMPRESSION requested unavailable codec {name}") from error

    async def encode(self, name: str, body: bytes) -> bytes:
        """Avoid blocking the event loop during large compression jobs.

        Args:
            name (str): Negotiated content coding.
            body (bytes): Complete representation.

        Returns:
            bytes: Encoded response body.

        Raises:
            KeyError: Unknown coding.
        """
        encoder = self.providers[name]
        if len(body) >= 64 * 1024:
            return await asyncio.to_thread(encoder, body)
        return encoder(body)

    @staticmethod
    def negotiate(accept: list[str], order: tuple[str, ...]) -> tuple[str | None, bool]:
        """Apply client weights first, with server order breaking ties.

        Args:
            accept (list[str]): All Accept-Encoding field values.
            order (tuple[str, ...]): Enabled server codings, most preferred first.

        Returns:
            tuple[str | None, bool]: Selected coding and whether identity is allowed.

        Raises:
            None.
        """
        weights: dict[str, float] = {}
        for item in parse_http_list(",".join(accept).lower()):
            name, _, params = item.strip().partition(";")
            name = name.strip()
            if not name:
                continue
            quality = 1.0
            if params:
                match = re.fullmatch(r"\s*q\s*=\s*(0(?:\.[0-9]{0,3})?|1(?:\.0{0,3})?)\s*", params)
                quality = float(match[1]) if match else 0.0
            # Never re-enable an explicitly refused coding from a duplicate field.
            weights[name] = min(quality, weights.get(name, 1.0))
        wildcard = weights.get("*", 0.0)
        identity = weights.get("identity", 1.0 if weights.get("*") != 0 else 0.0) > 0
        best, score = None, 0.0
        for name in order:
            quality = weights.get(name, wildcard)
            if quality > score:
                best, score = name, quality
        if weights.get("identity", 0.0) > score:
            best = None
        return best, identity
