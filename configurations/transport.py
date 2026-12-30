"""Direct TLS for the coordinator. Proxies never establish trust by header.

Import tls_options, local_tls from configurations.transport.

Class:
    None.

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

from configurations.abstraction import IConfiguration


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
