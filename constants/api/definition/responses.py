from typing import Any, Final

from constants.api.abstraction import IAPIConstant
from constants.api.message import APIMessage
from constants.exception import ExceptionMessage
from dtos.response.envelope import Envelope

UPLOAD_KEY = "DOCUMENT_UPLOAD_SUCCESS"
PRODUCT_LIST_KEY = "PRODUCT_LIST_SUCCESS"
PRODUCT_FETCH_KEY = "PRODUCT_FETCH_SUCCESS"
RELEASE_FETCH_KEY = "RELEASE_FETCH_SUCCESS"
RUN_CREATE_KEY = "RUN_CREATE_SUCCESS"
RUN_FETCH_KEY = "RUN_FETCH_SUCCESS"
RUN_LIST_KEY = "RUN_LIST_SUCCESS"
MAINTENANCE_CREATE_KEY = "MAINTENANCE_CREATE_SUCCESS"

# What the warehouse APIs answer, as the docs show it.
_RELEASE = "5d41402abc4b2a76b9719d911017c592"
_BASE = "7d793037a0760186574b0282f2f435e7"
_ARTIFACTS = {
    "line_financials": "artifact_0cc175b9c0f1b6a831c399e269772661",
    "daily_region_sales": "artifact_92eb5ffee6ae2fec3ad71c777531578f",
}
_PRODUCTS = {
    "products": [
        {
            "name": "line_financials",
            "squad": "SHARED_MODELS",
            "dependencies": [],
            "grain": ["order_id", "line_number"],
            "artifact": _ARTIFACTS["line_financials"],
        },
        {
            "name": "daily_region_sales",
            "squad": "SALES",
            "dependencies": ["line_financials"],
            "grain": ["order_date", "region"],
            "artifact": _ARTIFACTS["daily_region_sales"],
        },
    ]
}
_ROWS = {
    "release": _RELEASE,
    "sequence": 2,
    "artifact": _ARTIFACTS["daily_region_sales"],
    "row_count": 12031,
    "columns": [
        {"name": "order_date", "type": "DATE"},
        {"name": "region", "type": "VARCHAR"},
        {"name": "lines", "type": "BIGINT"},
        {"name": "net", "type": "DECIMAL(38,4)"},
    ],
    "rows": [["1992-01-01", "AFRICA", 7, "250514.8362"]],
    "limit": 1,
    "offset": 0,
}
_MANIFEST = {
    "id": _RELEASE,
    "sequence": 2,
    "base": _BASE,
    "published_at": "2026-01-01T00:00:00Z",
    "artifacts": _ARTIFACTS,
}
_ACCEPTED_RUN = {
    "urn": "9491cac5-a6ba-595a-88fc-63233677e648",
    "kind": "RELEASE",
    "status": "RUNNING",
    "products": ["daily_region_sales"],
    "force": False,
    "base": _BASE,
    "release": None,
    "error_code": None,
    "attempts": 0,
    "created_at": "2026-01-01T00:00:00Z",
    "finished_at": None,
    "actions": [{"product": "daily_region_sales", "action": "PLANNED", "artifact": None}],
    "detail": None,
}
_PUBLISHED_RUN = {
    **_ACCEPTED_RUN,
    "status": "PUBLISHED",
    "release": _RELEASE,
    "attempts": 1,
    "finished_at": "2026-01-01T00:00:12Z",
    "actions": [
        {"product": "daily_region_sales", "action": "BUILT", "artifact": _ARTIFACTS["daily_region_sales"]}
    ],
}
_MAINTENANCE_RUN = {
    **_ACCEPTED_RUN,
    "kind": "PRUNE",
    "products": [],
    "base": None,
    "actions": [],
}


def _response(key: str, message: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    example = {
        "transactionUrn": "017266f1-0230-4827-b931-13f1e229dbcf",
        "referenceUrn": "example-request",
        "status": "SUCCESS" if data is not None else "FAILED",
        "responseMessage": message,
        "responseKey": key,
        "data": data or {},
        "errors": [],
        "timestamp": "2026-01-01T00:00:00Z",
    }
    response = {
        "description": message,
        "content": {"application/json": {"example": example}},
    }
    if data is None:
        response["model"] = Envelope[dict[str, Any]]
    return response


class APIResponses(IAPIConstant):
    ERRORS: Final[dict[int, dict[str, Any]]] = {
        status: _response(key, getattr(ExceptionMessage, key))
        for status, key in (
            (400, "BAD_INPUT"),
            (401, "UNAUTHORIZED"),
            (403, "FORBIDDEN"),
            (404, "NOT_FOUND"),
            (409, "CONFLICT"),
            (413, "PAYLOAD_TOO_LARGE"),
            (422, "VALIDATION_ERROR"),
            (429, "TOO_MANY_REQUESTS"),
            (500, "INTERNAL_SERVER_ERROR"),
            (502, "BAD_GATEWAY"),
            (503, "SERVICE_UNAVAILABLE"),
        )
    }
    DOCUMENT_UPLOAD: Final[dict[int, dict[str, Any]]] = {
        201: _response(
            UPLOAD_KEY,
            APIMessage.DOCUMENT_UPLOADED,
            {
                "urn": "6adcaf71-baa5-4af0-bfd4-8ac4f7928c8b",
                "file_name": "report.pdf",
                "content_type": "application/pdf",
                "size_bytes": 20480,
                "created_at": "2026-01-01T00:00:00Z",
            },
        ),
        **ERRORS,
    }
    PRODUCT_LIST: Final[dict[int, dict[str, Any]]] = {
        200: _response(PRODUCT_LIST_KEY, APIMessage.PRODUCT_LISTED, _PRODUCTS),
        **ERRORS,
    }
    PRODUCT_FETCH: Final[dict[int, dict[str, Any]]] = {
        200: _response(PRODUCT_FETCH_KEY, APIMessage.PRODUCT_FETCHED, _ROWS),
        **ERRORS,
    }
    RELEASE_FETCH: Final[dict[int, dict[str, Any]]] = {
        200: _response(RELEASE_FETCH_KEY, APIMessage.RELEASE_FETCHED, _MANIFEST),
        **ERRORS,
    }
    RUN_CREATE: Final[dict[int, dict[str, Any]]] = {
        202: _response(RUN_CREATE_KEY, APIMessage.RUN_CREATED, _ACCEPTED_RUN),
        **ERRORS,
    }
    RUN_FETCH: Final[dict[int, dict[str, Any]]] = {
        200: _response(RUN_FETCH_KEY, APIMessage.RUN_FETCHED, _PUBLISHED_RUN),
        **ERRORS,
    }
    RUN_LIST: Final[dict[int, dict[str, Any]]] = {
        200: _response(
            RUN_LIST_KEY, APIMessage.RUN_LISTED, {"runs": [_PUBLISHED_RUN], "limit": 20, "offset": 0}
        ),
        **ERRORS,
    }
    MAINTENANCE_CREATE: Final[dict[int, dict[str, Any]]] = {
        202: _response(MAINTENANCE_CREATE_KEY, APIMessage.MAINTENANCE_CREATED, _MAINTENANCE_RUN),
        **ERRORS,
    }

    @property
    def entity(self) -> str:
        return "APIResponses"
