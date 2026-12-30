import argparse
import os
from pathlib import Path

from configurations.auth import service_tokens


def settings():
    parser = argparse.ArgumentParser(description="Serve verified warehouse releases")
    parser.add_argument("--db", type=Path, default=Path(".demo/warehouse.duckdb"))
    parser.add_argument("--scale", type=float, default=1)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    token = os.environ.get("WAREHOUSE_TOKEN")
    operator = os.environ.get("WAREHOUSE_OPERATOR_TOKEN")
    try:
        service_tokens(token, operator)
    except ValueError as error:
        parser.error(str(error))
    return args, token, operator
