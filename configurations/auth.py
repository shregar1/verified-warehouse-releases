import os
import secrets


def service_tokens(token, operator_token):
    reader = os.fsencode((token or "").strip())
    operator = os.fsencode((operator_token or "").strip())
    if not reader:
        raise ValueError("WAREHOUSE_TOKEN is required even on loopback")
    if secrets.compare_digest(reader, operator):
        raise ValueError("WAREHOUSE_OPERATOR_TOKEN must differ from WAREHOUSE_TOKEN")
    return reader, operator
