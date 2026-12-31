"""Provide runtime configurations operations.

Import settings from configurations.runtime.

Class:
    None.

Method:
    settings() (tuple): Read command-line arguments and validate server startup settings.

Var:
    DEFAULT_MAX_IN_FLIGHT (int): Concurrent requests admitted to one application.
    DEFAULT_MAX_CONNECTIONS (int): Open HTTP connections accepted by the worker.

Example:
    >>> from configurations.runtime import settings
    >>> callable(settings)
    True
"""

import argparse
import os
from pathlib import Path

from configurations.auth import service_tokens

DEFAULT_MAX_IN_FLIGHT = 64
DEFAULT_MAX_CONNECTIONS = 512


def settings():
    """Read command-line arguments and validate server startup settings.

    Args:
        None.

    Returns:
        tuple: Settings result.

    Raises:
        None.
    """
    parser = argparse.ArgumentParser(description="Serve verified warehouse releases")
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--max-in-flight", type=int,
        default=os.environ.get("WAREHOUSE_MAX_IN_FLIGHT", DEFAULT_MAX_IN_FLIGHT),
        help="Active HTTP requests per worker (default 64)",
    )
    parser.add_argument(
        "--max-connections", type=int,
        default=os.environ.get("WAREHOUSE_MAX_CONNECTIONS", DEFAULT_MAX_CONNECTIONS),
        help="Open HTTP connections including idle clients (default 512)",
    )
    args = parser.parse_args()
    if not 1 <= args.max_in_flight <= args.max_connections:
        parser.error("expected 1 <= --max-in-flight <= --max-connections")
    token = os.environ.get("WAREHOUSE_TOKEN")
    operator = os.environ.get("WAREHOUSE_OPERATOR_TOKEN")
    try:
        service_tokens(token, operator)
    except ValueError as error:
        parser.error(str(error))
    return args, token, operator
