"""The contracts that the warehouse layers share: registry entries, API constants, DTOs, the row
values of a product read, exceptions and the agent configuration. Then the guards of the running
application: its OpenAPI contract, sign-in, error envelope, production settings and simulation."""

import copy
import json
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated
from urllib.parse import unquote
from uuid import UUID, uuid4

import duckdb
import pytest
from fastapi import FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import ValidationError

from abstractions.configuration import ConfigurationLayer
from abstractions.exception import ExceptionLayer
from application import create_app
from configurations.runtime import Settings
from configurations.store import config_store
from constants.api.agent_access import APIAgentAccess
from constants.api.agent_action import AgentAction
from constants.api.definition import APIS, APIDefinition
from constants.api.definition.responses import APIResponses
from constants.api.description import APIDescription
from constants.api.operation_key import APIOperationKey
from constants.api.path import APIPath
from constants.api.size import APISize
from constants.api.summary import APISummary
from constants.api.tag import APITag
from constants.context import Context
from constants.layer.agent import IN_PROCESS_AGENTS, Agent
from constants.layer.orchestrator import Orchestrator
from constants.layer.repository import Repository
from constants.layer.service import Service
from constants.layer.utility import Utility
from constants.lookup.user_type import UserType
from constants.middleware.rate_limit import RateLimit
from constants.warehouse import (
    SQUAD_BUILDER,
    SQUAD_LABEL,
    ExitStatus,
    FailureCode,
    GateState,
    RunAction,
    RunKind,
    RunStatus,
    SourceKind,
    Squad,
    WarehouseLimit,
)
from dependencies.service import ServiceDependency
from dtos.agent.warehouse.audit import AuditResultDTO, AuditTaskDTO
from dtos.agent.warehouse.build import BuildResultDTO, BuildTaskDTO
from dtos.agent.warehouse.certify import CertifyTaskDTO
from dtos.agent.warehouse.prune import BackupResultDTO, BackupTaskDTO, PruneResultDTO, PruneTaskDTO
from dtos.agent.warehouse.read import ReadResultDTO, ReadTaskDTO, json_value
from dtos.agent.warehouse.release import CandidateTaskDTO, PublishTaskDTO, ReleaseTaskDTO, RunResultDTO
from dtos.configuration.auth.agent import AgentConfigurationDTO, AgentCredentialDTO
from dtos.middleware.api import APIDTO
from dtos.middleware.payload import PayloadSizeDTO
from dtos.request.maintenance.create import MaintenanceCreateRequestDTO
from dtos.request.product.fetch import ProductFetchQueryDTO, ProductFetchRequestDTO
from dtos.request.product.list import ProductListRequestDTO
from dtos.request.release.fetch import ReleaseFetchRequestDTO
from dtos.request.run.create import RunCreateRequestDTO
from dtos.request.run.fetch import RunFetchRequestDTO
from dtos.request.run.list import RunListRequestDTO
from dtos.response.envelope import Envelope
from dtos.response.maintenance.create import MaintenanceCreateResponseDTO
from dtos.response.product.fetch import ProductFetchResponseDTO
from dtos.response.product.list import ProductListResponseDTO
from dtos.response.release.fetch import ReleaseFetchResponseDTO
from dtos.response.run.fetch import RunResponseDTO
from dtos.response.run.list import RunListResponseDTO
from dtos.warehouse.artifact import ArtifactDTO, EvidenceDTO
from dtos.warehouse.principal import PrincipalDTO
from dtos.warehouse.product import ColumnDTO, ProductDTO
from dtos.warehouse.release import CandidateDTO, ReleaseDTO
from dtos.warehouse.run import RunDTO, RunProductDTO
from dtos.warehouse.source import SourceDTO
from exceptions.app.abstraction import IAppException
from exceptions.app.warehouse import IWarehouseException, errors
from middlewares.request.payload_size import PayloadSizeMiddleware
from scripts.simulation import __main__ as simulation
from utilities.request.context import get_request_context
from utilities.request.response import handle_exception, handle_validation_error

RELEASE = "0123456789abcdef" * 2
ARTIFACT = "artifact_" + "a" * 32
OTHER = "artifact_" + "b" * 32
CONTRACT = "c" * 64
NOW = datetime(2026, 1, 1, 12, 0, 0)


def members(constant) -> dict:
    return {name: value for name, value in vars(constant).items() if name.isupper()}


def values(constant) -> set[str]:
    return set(members(constant).values())


def test_every_squad_has_one_external_builder():
    assert values(Squad) == {"SHARED_MODELS", "SALES", "FULFILLMENT", "REPORTING"}
    assert dict(SQUAD_BUILDER) == {
        Squad.SHARED_MODELS: Agent.SHARED_MODELS_BUILDER,
        Squad.SALES: Agent.SALES_BUILDER,
        Squad.FULFILLMENT: Agent.FULFILLMENT_BUILDER,
        Squad.REPORTING: Agent.REPORTING_BUILDER,
    }
    assert dict(SQUAD_LABEL) == {
        Squad.SHARED_MODELS: "Shared models",
        Squad.SALES: "Sales",
        Squad.FULFILLMENT: "Fulfillment",
        Squad.REPORTING: "Reporting",
    }
    assert set(SQUAD_BUILDER.values()) <= values(Agent) - IN_PROCESS_AGENTS - {Agent.ANALYST}
    assert IN_PROCESS_AGENTS == {Agent.CONTRACT_VERIFIER, Agent.RELEASE_COORDINATOR, Agent.JANITOR}


def test_the_read_time_limit_and_exit_statuses():
    assert WarehouseLimit.READ_TIMEOUT_SECONDS == 30
    # The service unit restarts after every failure but 78 (design 1.4 and 8).
    assert members(ExitStatus) == {
        "CLEAN": 0,
        "ENGINE_FAILED": 70,
        "DATABASE_NOT_OWNED": 75,
        "CONFIGURATION": 78,
    }


def named(*names: str) -> dict[str, str]:
    """A constants class in which every value is its own name."""
    return {name: name for name in names}


def test_the_values_that_are_stored_answered_and_read_from_a_token():
    # The catalog keeps these, its CHECKs name them (design 3.2) and the API answers with them.
    assert members(RunStatus) == named("RUNNING", "PUBLISHED", "UNCHANGED", "SUCCEEDED", "FAILED")
    assert members(RunKind) == named("RELEASE", "PRUNE", "BACKUP", "INTEGRITY")
    assert members(RunAction) == named("PLANNED", "BUILT", "REUSED")
    assert members(SourceKind) == named("FIXTURE", "TPCH")
    # Why a run failed (design 5.4).
    assert members(FailureCode) == named(
        "CONTRACT_FAILED",
        "BUILD_FAILED",
        "RESOURCE_EXHAUSTED",
        "BUILD_TIMEOUT",
        "RUN_TIMEOUT",
        "STALE_BASE",
        "FENCED",
        "PUBLICATION_REFUSED",
        "PRUNE_FAILED",
        "BACKUP_FAILED",
        "INTEGRITY_FAILED",
        "SHUTDOWN",
        "INTERRUPTED",
        "INTERNAL",
    )
    assert members(GateState) == named("STARTING", "ACTIVE", "FENCED", "STOPPING")
    # The claim of a token that lists the squads a person belongs to (design 5.8).
    assert Context.SQUADS == "squads"


def test_layer_keys_user_types_and_tags():
    # A key is its own name, so no two keys of a registry can collide.
    for constant in (Agent, Service, Orchestrator, Repository, Utility):
        assert {name: name for name in members(constant)} == members(constant), constant.__name__
    assert set(members(Repository)) >= {
        "BLACKLIST",
        "WAREHOUSE_SOURCE",
        "WAREHOUSE_ARTIFACT",
        "WAREHOUSE_EVIDENCE",
        "WAREHOUSE_RELEASE",
        "WAREHOUSE_RUN",
        "WAREHOUSE_PRUNE",
        "WAREHOUSE_READER",
    }
    assert set(members(Utility)) >= {
        "DUCKDB_DATABASE",
        "WAREHOUSE_GATE",
        "WAREHOUSE_ENTITLEMENT",
        "WAREHOUSE_DIGEST",
        "WAREHOUSE_PLAN",
        "WAREHOUSE_EVENTS",
    }
    assert (UserType.ADMIN, UserType.ENGINEER, UserType.ANALYST) == ("ADMIN", "ENGINEER", "ANALYST")
    tags = (APITag.PRODUCT, APITag.RELEASE, APITag.RUN, APITag.MAINTENANCE)
    assert tags == ("PRODUCT", "RELEASE", "RUN", "MAINTENANCE")


@pytest.mark.parametrize(
    ("access", "action", "blocked"),
    [
        (APIAgentAccess.EXTERNAL_READ, AgentAction.READ, IN_PROCESS_AGENTS),
        (APIAgentAccess.BUILDER_READ, AgentAction.READ, IN_PROCESS_AGENTS | {Agent.ANALYST}),
        (APIAgentAccess.BUILDER_WRITE, AgentAction.WRITE, IN_PROCESS_AGENTS | {Agent.ANALYST}),
    ],
)
def test_no_in_process_agent_may_use_a_warehouse_api(access, action, blocked):
    assert access.action == action
    assert access.blocked == blocked


@pytest.mark.parametrize(
    ("operation", "path", "url"),
    [
        ("PRODUCT_LIST", APIPath.PRODUCT_LIST, "/api/v1/product/list"),
        ("PRODUCT_FETCH", APIPath.PRODUCT_FETCH, "/api/v1/product/{name}/fetch"),
        ("RELEASE_FETCH", APIPath.RELEASE_FETCH, "/api/v1/release/fetch"),
        ("RUN_CREATE", APIPath.RUN_CREATE, "/api/v1/run/create"),
        ("RUN_FETCH", APIPath.RUN_FETCH, "/api/v1/run/{urn}/fetch"),
        ("RUN_LIST", APIPath.RUN_LIST, "/api/v1/run/list"),
        ("MAINTENANCE_CREATE", APIPath.ADMIN_MAINTENANCE_CREATE, "/api/v1/admin/maintenance/create"),
    ],
)
def test_each_operation_has_its_registry_entries(operation, path, url):
    assert path.url == url
    assert getattr(Service, operation) == getattr(Orchestrator, operation) == operation
    assert getattr(APIOperationKey, operation) == operation.lower()
    assert getattr(APISummary, operation)
    assert getattr(APIDescription, operation).does
    assert getattr(APIResponses, operation)


def test_bodies_of_run_requests_are_small():
    for size, limit in ((APISize.RUN_CREATE, 4096), (APISize.MAINTENANCE_CREATE, 1024)):
        # One limit for a body sent as JSON or text, as a file or as a form, and no file in a form.
        assert size == PayloadSizeDTO(
            max_body_bytes=limit, max_file_bytes=limit, max_upload_bytes=limit, max_files=0
        )


def size_limited(path, size) -> tuple[FastAPI, list[int]]:
    """A route behind the size limits of one definition. It lists the length of every body it got."""
    app = FastAPI()
    received = []

    @app.post(path.url)
    async def take(request: Request):
        received.append(len(await request.body()))

    # The size of a definition reaches the middleware as a rule for its method and path.
    rule = APIDTO.model_construct(method="POST", path=path, size=size)
    app.add_middleware(PayloadSizeMiddleware, rules=[rule])
    return app, received


@pytest.mark.parametrize(
    "content_type",
    [
        "application/json",
        "text/plain",
        "application/octet-stream",
        "image/png",
        "multipart/form-data; boundary=b",
        "multipart/mixed; boundary=b",
    ],
)
@pytest.mark.parametrize(
    ("path", "size", "limit"),
    [
        (APIPath.RUN_CREATE, APISize.RUN_CREATE, 4096),
        (APIPath.ADMIN_MAINTENANCE_CREATE, APISize.MAINTENANCE_CREATE, 1024),
    ],
)
def test_no_content_type_takes_a_run_request_past_its_body_limit(path, size, limit, content_type):
    app, received = size_limited(path, size)
    headers = {"content-type": content_type}
    with TestClient(app) as client:
        assert client.post(path.url, content=b"x" * limit, headers=headers).status_code == 200
        assert client.post(path.url, content=b"x" * (limit + 1), headers=headers).status_code == 413
    # The application never saw the larger one.
    assert received == [limit]


@pytest.mark.parametrize(
    ("path", "size"),
    [
        (APIPath.RUN_CREATE, APISize.RUN_CREATE),
        (APIPath.ADMIN_MAINTENANCE_CREATE, APISize.MAINTENANCE_CREATE),
    ],
    ids=["run", "maintenance"],
)
def test_a_run_request_takes_no_file(path, size):
    app, received = size_limited(path, size)
    with TestClient(app) as client:
        refused = client.post(path.url, files={"file": ("a.txt", b"x")})
        assert refused.status_code == 413, refused.text
        assert refused.json()["responseKey"] == "TOO_MANY_FILES"
        assert received == []
        # A form without a file is within the limits. A part without a file name is a text field.
        assert client.post(path.url, files={"note": (None, "x")}).status_code == 200


# From one to two files of 2 to 4 bytes each, and text fields of at most 4 bytes.
SMALL_FORM = PayloadSizeDTO(min_files=1, max_files=2, min_file_bytes=2, max_file_bytes=4, max_field_bytes=4)


def part(name: str, content: bytes, filename: str | None = "a.txt") -> tuple:
    return name, (filename, content)


@pytest.mark.parametrize(
    ("parts", "status", "message"),
    [
        ([part("a", b"12"), part("note", b"1234", None)], 200, None),
        ([part("a", b"1234"), part("b", b"1234")], 200, None),
        ([part("a", b"12"), part("b", b"12"), part("c", b"12")], 413, "Upload no more than 2 file(s)"),
        ([part("note", b"x", None)], 400, "Upload at least 1 file(s)"),
        ([part("a", b"12345")], 413, "Each file cannot be more than 4 bytes"),
        ([part("a", b"1")], 400, "Each file must be at least 2 bytes"),
        (
            [part("a", b"12"), part("note", b"12345", None)],
            413,
            "Each form field cannot be more than 4 bytes",
        ),
    ],
    ids=[
        "within",
        "at-the-maximums",
        "too-many-files",
        "too-few-files",
        "file-too-large",
        "file-too-small",
        "field-too-large",
    ],
)
def test_every_part_of_a_form_is_held_to_the_limits(parts, status, message):
    app, received = size_limited(APIPath.RUN_CREATE, SMALL_FORM)
    with TestClient(app) as client:
        response = client.post(APIPath.RUN_CREATE.url, files=parts)
    assert response.status_code == status, response.text
    # A refused form never reaches the application.
    assert bool(received) == (status == 200)
    if message:
        assert response.json()["responseMessage"] == message


@pytest.mark.parametrize(
    ("method", "path", "rule", "requests"),
    [
        ("POST", "/api/v1/run/create", "run_create", 6),
        ("POST", "/api/v1/run/create/", "run_create", 6),
        ("POST", "/api/v1/admin/maintenance/create", "maintenance_create", 2),
        ("GET", "/api/v1/run/create", None, None),
        ("GET", "/api/v1/run/list", None, None),
    ],
)
def test_starting_runs_has_its_own_rate_limit(method, path, rule, requests):
    matched = [found for found in RateLimit.RULES if found.matches(method, path)]
    assert [found.name for found in matched] == ([rule] if rule else [])
    for found in matched:
        assert (found.limit.requests, found.limit.window_seconds) == (requests, 60)


@pytest.mark.parametrize(
    ("responses", "status", "model"),
    [
        (APIResponses.PRODUCT_LIST, 200, ProductListResponseDTO),
        (APIResponses.PRODUCT_FETCH, 200, ProductFetchResponseDTO),
        (APIResponses.RELEASE_FETCH, 200, ReleaseFetchResponseDTO),
        (APIResponses.RUN_CREATE, 202, RunResponseDTO),
        (APIResponses.RUN_FETCH, 200, RunResponseDTO),
        (APIResponses.RUN_LIST, 200, RunListResponseDTO),
        (APIResponses.MAINTENANCE_CREATE, 202, MaintenanceCreateResponseDTO),
    ],
)
def test_documented_examples_fit_the_response_models(responses, status, model):
    assert set(responses) == {status, *APIResponses.ERRORS}
    for code, response in responses.items():
        example = response["content"]["application/json"]["example"]
        if code == status:
            assert example["status"] == "SUCCESS"
            Envelope[model].model_validate(example)
        else:
            assert example["status"] == "FAILED"
            Envelope[dict].model_validate(example)


def test_not_found_is_documented():
    example = APIResponses.ERRORS[404]["content"]["application/json"]["example"]
    assert example["responseKey"] == "NOT_FOUND"


@pytest.mark.parametrize(
    ("model", "valid"),
    [
        (ProductListRequestDTO, {}),
        (ProductFetchRequestDTO, {"name": "daily_region_sales"}),
        (ReleaseFetchRequestDTO, {}),
        (RunCreateRequestDTO, {"request_urn": str(uuid4())}),
        (RunFetchRequestDTO, {"urn": str(uuid4())}),
        (RunListRequestDTO, {}),
        (MaintenanceCreateRequestDTO, {"request_urn": str(uuid4()), "kind": "PRUNE"}),
    ],
)
def test_requests_refuse_unknown_fields(model, valid):
    model.model_validate(valid)
    with pytest.raises(ValidationError, match="extra_forbidden"):
        model.model_validate({**valid, "extra": "1"})


def test_product_read_window():
    default = ProductFetchQueryDTO()
    assert (default.release, default.limit, default.offset) == (None, 100, 0)
    ProductFetchQueryDTO(limit=1, offset=9_999)
    ProductFetchQueryDTO(limit=1_000, offset=9_000, release=RELEASE)
    for refused in (
        {"limit": 0},
        {"limit": 1_001},
        {"offset": -1},
        {"limit": 1_000, "offset": 9_001},
        {"limit": 1, "offset": 10_000},
        {"release": ""},
        {"release": "abc"},
        {"release": RELEASE.upper()},
        {"release": RELEASE + "\n"},
    ):
        with pytest.raises(ValidationError):
            ProductFetchQueryDTO.model_validate(refused)
    for name in ("x" * 256, "a\x00"):
        with pytest.raises(ValidationError):
            ProductFetchRequestDTO(name=name)
    # A name that no product has is for the registry to answer with 404, a blank one too.
    for name in (" ", "\u00a0", "Daily Sales"):
        assert ProductFetchRequestDTO(name=name).name == name


def test_a_caller_is_told_how_far_into_a_product_reads_go():
    window = WarehouseLimit.READ_WINDOW_MAX
    offset = ProductFetchRequestDTO.model_json_schema()["properties"]["offset"]
    assert f"offset plus limit can be at most {window}" in offset["description"]
    assert offset["maximum"] == window - 1
    assert f"Only the first {window} rows" in APIDescription.PRODUCT_FETCH.text([UserType.ANALYST])


@pytest.mark.parametrize("name", ["%20", "%C2%A0", "%E3%80%80", "Daily%20Sales"])
def test_every_product_name_that_a_path_lets_through_makes_a_request(name):
    app = FastAPI()

    # The name is bound like this and the request built in the handler, where a refusal would be a 500.
    @app.get("/product/{name}/fetch")
    def read(name: Annotated[str, Path(max_length=255, pattern="^[^\\x00]+$")]):
        return {"name": ProductFetchRequestDTO(name=name).name}

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(f"/product/{name}/fetch")
    assert response.status_code == 200
    assert response.json() == {"name": unquote(name)}


def test_a_window_too_far_is_a_validation_error_at_the_api():
    app = FastAPI()
    app.add_exception_handler(RequestValidationError, handle_validation_error)

    @app.get("/rows")
    def rows(query: Annotated[ProductFetchQueryDTO, Query()]):
        return {"offset": query.offset}

    with TestClient(app) as client:
        assert client.get("/rows?offset=9900").json() == {"offset": 9900}
        refused = client.get("/rows?offset=9901")
        assert refused.status_code == 422
        assert refused.json()["responseKey"] == "VALIDATION_ERROR"


def test_run_create_request():
    urn = uuid4()
    request = RunCreateRequestDTO(request_urn=str(urn))
    assert (request.request_urn, request.products, request.force) == (urn, [], False)
    RunCreateRequestDTO(request_urn=urn, products=[f"p{n}" for n in range(32)], force=True)
    for refused in (
        {},
        {"request_urn": "not-a-uuid"},
        {"request_urn": str(urn), "products": [f"p{n}" for n in range(33)]},
        {"request_urn": str(urn), "products": ["daily_region_sales", "daily_region_sales"]},
        {"request_urn": str(urn), "products": ["Daily Sales"]},
        {"request_urn": str(urn), "products": ["a; DROP TABLE x"]},
        {"request_urn": str(urn), "products": "daily_region_sales"},
        {"request_urn": str(urn), "force": "yes"},
    ):
        with pytest.raises(ValidationError):
            RunCreateRequestDTO.model_validate(refused)


def test_run_read_and_list_requests():
    urn = uuid4()
    assert RunFetchRequestDTO(urn=str(urn)).wait_seconds == 0
    assert RunFetchRequestDTO(urn=urn, wait_seconds=25).wait_seconds == 25
    for refused in ({"urn": urn, "wait_seconds": 26}, {"urn": urn, "wait_seconds": -1}, {"urn": "1"}):
        with pytest.raises(ValidationError):
            RunFetchRequestDTO.model_validate(refused)

    page = RunListRequestDTO()
    assert (page.limit, page.offset, page.status, page.kind) == (20, 0, None, None)
    RunListRequestDTO(limit=100, offset=10_000, status=RunStatus.FAILED, kind=RunKind.BACKUP)
    for refused in (
        {"limit": 101},
        {"limit": 0},
        {"offset": -1},
        {"offset": 10_001},
        {"status": "DONE"},
        {"kind": ""},
    ):
        with pytest.raises(ValidationError):
            RunListRequestDTO.model_validate(refused)


def test_texts_about_current_products_and_forced_rebuilds():
    # A current product is rebuilt only with force (design 4.1), and force is refused to every caller
    # who works through an agent, an administrator too (design 5.8).
    assert "UNCHANGED" in APIDescription.RUN_CREATE.does
    force = RunCreateRequestDTO.model_fields["force"].description
    for text in (errors.ForceForbiddenError().message, force):
        assert "administrator" in text and "agent" in text


@pytest.mark.parametrize("kind", [RunKind.PRUNE, RunKind.BACKUP, RunKind.INTEGRITY])
def test_maintenance_kinds(kind):
    assert MaintenanceCreateRequestDTO(request_urn=uuid4(), kind=kind).kind == kind


def test_a_release_is_no_maintenance():
    with pytest.raises(ValidationError):
        MaintenanceCreateRequestDTO(request_urn=uuid4(), kind=RunKind.RELEASE)


def test_a_maintenance_request_must_give_its_id_and_its_kind():
    # Without the id a repeat would start another run, and no kind is safe to assume.
    urn = str(uuid4())
    for refused in (
        {},
        {"request_urn": urn},
        {"kind": RunKind.PRUNE},
        {"request_urn": None, "kind": RunKind.PRUNE},
        {"request_urn": urn, "kind": None},
    ):
        with pytest.raises(ValidationError):
            MaintenanceCreateRequestDTO.model_validate(refused)


def release(**changes) -> ReleaseDTO:
    return ReleaseDTO(
        **{"id": RELEASE, "sequence": 1, "artifacts": {"sales": ARTIFACT}, "published_at": NOW, **changes}
    )


# Every record (design 2.1) and every task and result (design 5.2), with a valid value for each field.
RECORDS = {
    ProductDTO: {
        "name": "daily_region_sales",
        "squad": Squad.SALES,
        "dependencies": ("line_financials",),
        "grain": ("order_date", "region"),
        "sql": "SELECT 1 FROM {line_financials}",
        "reference": "SELECT 1",
    },
    ColumnDTO: {"name": "net", "type": "DECIMAL(24,4)"},
    ReleaseDTO: {
        "id": RELEASE,
        "sequence": 2,
        "artifacts": {"sales": ARTIFACT},
        "base_id": RELEASE,
        "published_at": NOW,
    },
    CandidateDTO: {"run_urn": "run", "base_id": RELEASE, "artifacts": {"sales": ARTIFACT}},
    RunProductDTO: {
        "product": "sales",
        "product_squad": Squad.SALES,
        "requested": True,
        "requester_is_admin": False,
        "requester_squad": Squad.SALES,
        "action": RunAction.BUILT,
        "artifact_id": ARTIFACT,
    },
    RunDTO: {
        "urn": "run",
        "kind": RunKind.RELEASE,
        "status": RunStatus.FAILED,
        "requested_by": "owner",
        "requester_type": UserType.ENGINEER,
        "agent": Agent.SALES_BUILDER,
        "squad": Squad.SALES,
        "products": ("sales",),
        "force": False,
        "request_key": "key",
        "request_digest": "digest",
        "boot_id": "boot",
        "base_id": RELEASE,
        "release_id": None,
        "attempts": 1,
        "error_code": FailureCode.STALE_BASE,
        "detail": "sales",
        "created_at": NOW,
        "finished_at": NOW,
        "run_products": (),
    },
    PrincipalDTO: {
        "subject": "owner",
        "user_type": UserType.ENGINEER,
        "agent": Agent.SALES_BUILDER,
        "squads": frozenset({Squad.SALES}),
    },
    ArtifactDTO: {
        "id": ARTIFACT,
        "product": "sales",
        "product_squad": Squad.SALES,
        "builder_squad": Squad.SALES,
        "built_by": Agent.SALES_BUILDER,
        "source_id": "s",
        "contract": CONTRACT,
        "engine": "v1.4.4",
        "inputs": {"line_financials": OTHER},
        "run_urn": "run",
        "build_ms": 1,
        "created_at": NOW,
        "dropped_at": NOW,
    },
    EvidenceDTO: {
        "artifact_id": ARTIFACT,
        "product": "sales",
        "source_id": "s",
        "contract": CONTRACT,
        "engine": "v1.4.4",
        "built_by": Agent.SALES_BUILDER,
        "verified_by": Agent.CONTRACT_VERIFIER,
        "schema_ok": True,
        "grain_ok": True,
        "reconciled": True,
        "row_count": 3,
        "fingerprint": "0",
        "run_urn": "run",
        "verified_at": NOW,
    },
    SourceDTO: {"id": "s", "kind": SourceKind.TPCH, "scale": 0.01, "created_at": NOW},
    ReleaseTaskDTO: {"run_urn": "run", "products": ("sales",), "force": False},
    RunResultDTO: {"run_urn": "run", "status": RunStatus.PUBLISHED, "release": release(), "attempts": 1},
    CandidateTaskDTO: {"run_urn": "run", "base": release(), "products": ("sales",), "force": True},
    PublishTaskDTO: {"candidate": CandidateDTO(run_urn="run", base_id=None, artifacts={"sales": ARTIFACT})},
    BuildTaskDTO: {
        "run_urn": "run",
        "product": "sales",
        "inputs": {"line_financials": OTHER},
        "source_id": "s",
    },
    BuildResultDTO: {"product": "sales", "artifact_id": ARTIFACT, "rows": 3, "build_ms": 5},
    CertifyTaskDTO: {"run_urn": "run", "product": "sales", "artifact_id": ARTIFACT},
    AuditTaskDTO: {"run_urn": "run"},
    AuditResultDTO: {"faults": ("sales: the table is missing",)},
    PruneTaskDTO: {"run_urn": "run"},
    PruneResultDTO: {"tables": (ARTIFACT,), "releases": (RELEASE,)},
    BackupTaskDTO: {"run_urn": "run"},
    BackupResultDTO: {"path": "/backups/warehouse.duckdb", "bytes": 4096},
    ReadTaskDTO: {"product": "sales", "release_id": RELEASE, "limit": 100, "offset": 0},
    ReadResultDTO: {
        "product": "sales",
        "release_id": RELEASE,
        "sequence": 1,
        "artifact_id": ARTIFACT,
        "row_count": 1,
        "columns": (ColumnDTO(name="net", type="DECIMAL(24,4)"),),
        "rows": (("1.5",),),
        "limit": 100,
        "offset": 0,
    },
}


@pytest.mark.parametrize("model", RECORDS, ids=lambda model: model.__name__)
def test_records_have_exactly_these_fields_and_never_change(model):
    record = model(**RECORDS[model])
    assert set(model.model_fields) == set(RECORDS[model])
    field = next(iter(RECORDS[model]))
    with pytest.raises(ValidationError, match="frozen_instance"):
        setattr(record, field, getattr(record, field))
    with pytest.raises(ValidationError, match="extra_forbidden"):
        model(**RECORDS[model], extra=1)


REQUESTS = (
    ProductListRequestDTO,
    ProductFetchRequestDTO,
    ReleaseFetchRequestDTO,
    RunCreateRequestDTO,
    RunFetchRequestDTO,
    RunListRequestDTO,
    MaintenanceCreateRequestDTO,
)

# The fields of a record, task, result or request that may be left out, with what they then hold.
# Every field that is not listed here must be given.
DEFAULTS = {
    ReleaseDTO: {"base_id": None},
    RunProductDTO: {"requester_squad": None, "action": RunAction.PLANNED, "artifact_id": None},
    RunDTO: {
        "agent": None,
        "squad": None,
        "products": (),
        "force": False,
        "request_key": None,
        "request_digest": None,
        "base_id": None,
        "release_id": None,
        "attempts": 0,
        "error_code": None,
        "detail": None,
        "finished_at": None,
        "run_products": (),
    },
    PrincipalDTO: {"agent": None, "squads": frozenset()},
    ArtifactDTO: {"dropped_at": None},
    RunResultDTO: {"release": None},
    ReadTaskDTO: {"release_id": None, "limit": 100, "offset": 0},
    ProductFetchRequestDTO: {"release": None, "limit": 100, "offset": 0},
    RunCreateRequestDTO: {"products": [], "force": False},
    RunFetchRequestDTO: {"wait_seconds": 0},
    RunListRequestDTO: {"limit": 20, "offset": 0, "status": None, "kind": None},
}


@pytest.mark.parametrize("model", [*RECORDS, *REQUESTS], ids=lambda model: model.__name__)
def test_only_these_fields_may_be_left_out(model):
    left_out = {
        name: field.get_default(call_default_factory=True)
        for name, field in model.model_fields.items()
        if not field.is_required()
    }
    assert left_out == DEFAULTS.get(model, {})


NOT_A_NAME = "sales; DROP TABLE release"
NOT_AN_ARTIFACT = ARTIFACT + "; DROP TABLE release"
NOT_A_RELEASE = "F" * 32
NOT_A_CONTRACT = "c" * 63

# Every field of those that names a product, a column of its grain, an artifact, a release or a contract
# digest, with a value that is none. Artifact ids are placed in SQL text, so this is what keeps text out.
NOT_IDENTIFIERS = [
    (ProductDTO, "name", NOT_A_NAME),
    (ProductDTO, "dependencies", (NOT_A_NAME,)),
    (ProductDTO, "grain", (NOT_A_NAME,)),
    (ReleaseDTO, "id", NOT_A_RELEASE),
    (ReleaseDTO, "base_id", NOT_A_RELEASE),
    (ReleaseDTO, "artifacts", {"sales": NOT_AN_ARTIFACT}),
    (CandidateDTO, "base_id", NOT_A_RELEASE),
    (CandidateDTO, "artifacts", {"sales": NOT_AN_ARTIFACT}),
    (RunProductDTO, "product", NOT_A_NAME),
    (RunProductDTO, "artifact_id", NOT_AN_ARTIFACT),
    (RunDTO, "products", (NOT_A_NAME,)),
    (RunDTO, "base_id", NOT_A_RELEASE),
    (RunDTO, "release_id", NOT_A_RELEASE),
    (ArtifactDTO, "id", NOT_AN_ARTIFACT),
    (ArtifactDTO, "product", NOT_A_NAME),
    (ArtifactDTO, "contract", NOT_A_CONTRACT),
    (ArtifactDTO, "inputs", {"line_financials": NOT_AN_ARTIFACT}),
    (EvidenceDTO, "artifact_id", NOT_AN_ARTIFACT),
    (EvidenceDTO, "product", NOT_A_NAME),
    (EvidenceDTO, "contract", NOT_A_CONTRACT),
    (ReleaseTaskDTO, "products", (NOT_A_NAME,)),
    (CandidateTaskDTO, "products", (NOT_A_NAME,)),
    (BuildTaskDTO, "product", NOT_A_NAME),
    (BuildTaskDTO, "inputs", {NOT_A_NAME: OTHER}),
    (BuildTaskDTO, "inputs", {"line_financials": NOT_AN_ARTIFACT}),
    (BuildResultDTO, "product", NOT_A_NAME),
    (BuildResultDTO, "artifact_id", NOT_AN_ARTIFACT),
    (CertifyTaskDTO, "product", NOT_A_NAME),
    (CertifyTaskDTO, "artifact_id", NOT_AN_ARTIFACT),
    (PruneResultDTO, "tables", (NOT_AN_ARTIFACT,)),
    (PruneResultDTO, "releases", (NOT_A_RELEASE,)),
    (ReadTaskDTO, "product", NOT_A_NAME),
    (ReadTaskDTO, "release_id", NOT_A_RELEASE),
    (ReadResultDTO, "product", NOT_A_NAME),
    (ReadResultDTO, "release_id", NOT_A_RELEASE),
    (ReadResultDTO, "artifact_id", NOT_AN_ARTIFACT),
]


@pytest.mark.parametrize(
    ("model", "field", "value"),
    NOT_IDENTIFIERS,
    ids=[f"{model.__name__}.{field}" for model, field, _ in NOT_IDENTIFIERS],
)
def test_identifier_fields_take_only_identifiers(model, field, value):
    with pytest.raises(ValidationError) as refused:
        model(**{**RECORDS[model], field: value})
    assert {error["loc"][0] for error in refused.value.errors()} == {field}


def test_releases_and_candidates_never_change():
    source = {"sales": ARTIFACT}
    published = release(artifacts=source)
    source["other"] = OTHER
    assert published.artifacts == {"sales": ARTIFACT}
    with pytest.raises(TypeError):
        published.artifacts["sales"] = OTHER
    with pytest.raises(ValidationError):
        published.sequence = 2
    assert copy.deepcopy(published) == published.model_copy(deep=True) == published
    assert published.model_dump()["artifacts"] == {"sales": ARTIFACT}
    assert ReleaseDTO.model_validate_json(published.model_dump_json()) == published

    candidate = CandidateDTO(run_urn="run", base_id=None, artifacts=published.artifacts)
    moved = candidate.model_copy(update={"base_id": published.id})
    assert moved.base_id == RELEASE and candidate.base_id is None
    assert dict(moved.artifacts) == {"sales": ARTIFACT}


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "f" * 31},
        {"id": "F" * 32},
        {"base_id": "x" * 32},
        {"sequence": 0},
        {"artifacts": {"sales": "artifact_x"}},
        {"artifacts": {"sales": ARTIFACT + "\n"}},
        {"artifacts": {"sales": ARTIFACT + "; DROP TABLE release"}},
        {"artifacts": {"Sales": ARTIFACT}},
        {"extra": 1},
    ],
)
def test_identifiers_must_match_their_patterns(changes):
    with pytest.raises(ValidationError):
        release(**changes)


def test_product_and_record_rules():
    product = {
        "name": "daily_region_sales",
        "squad": Squad.SALES,
        "dependencies": ("line_financials",),
        "grain": ("order_date", "region"),
        "sql": "SELECT 1 FROM {line_financials}",
        "reference": "SELECT 1",
    }
    ProductDTO(**product)
    for changes in ({"squad": "MARKETING"}, {"grain": ()}, {"grain": ("Order Date",)}, {"name": "a b"}):
        with pytest.raises(ValidationError):
            ProductDTO(**{**product, **changes})

    line = RunProductDTO(
        product="sales",
        product_squad=Squad.SALES,
        requested=True,
        requester_is_admin=False,
        requester_squad=Squad.SALES,
    )
    assert line.action == RunAction.PLANNED and line.artifact_id is None
    run = {
        "urn": "run",
        "kind": RunKind.RELEASE,
        "status": RunStatus.FAILED,
        "requested_by": "owner",
        "requester_type": "ADMIN",
        "boot_id": "boot",
        "error_code": FailureCode.STALE_BASE,
        "created_at": NOW,
        "run_products": (line,),
    }
    assert RunDTO(**run).run_products == (line,)
    for changes in (
        {"kind": "REBUILD"},
        {"status": "DONE"},
        {"error_code": "OOPS"},
        {"detail": "x" * 501},
        {"squad": "MARKETING"},
    ):
        with pytest.raises(ValidationError):
            RunDTO(**{**run, **changes})

    source = RECORDS[SourceDTO]
    for kind in values(SourceKind):
        assert SourceDTO(**{**source, "kind": kind}).kind == kind
    for changes in (
        {"scale": 0},
        {"scale": -1},
        {"scale": float("inf")},
        {"scale": float("nan")},
        {"kind": "CSV"},
    ):
        with pytest.raises(ValidationError):
            SourceDTO(**{**source, **changes})


def test_catalog_records_leave_identities_to_the_catalog():
    # A privileged builder must reach the catalog, whose CHECK refuses it.
    artifact = ArtifactDTO(
        id=ARTIFACT,
        product="sales",
        product_squad=Squad.SALES,
        builder_squad=Squad.REPORTING,
        built_by=Agent.RELEASE_COORDINATOR,
        source_id="s",
        contract=CONTRACT,
        engine="v1.4.4",
        inputs={"line_financials": OTHER},
        run_urn="run",
        build_ms=1,
        created_at=NOW,
    )
    assert artifact.dropped_at is None
    evidence = EvidenceDTO(
        artifact_id=ARTIFACT,
        product="sales",
        source_id="s",
        contract=CONTRACT,
        engine="v1.4.4",
        built_by=Agent.SALES_BUILDER,
        verified_by=Agent.SALES_BUILDER,
        schema_ok=True,
        grain_ok=True,
        reconciled=True,
        row_count=0,
        fingerprint="0",
        run_urn="run",
        verified_at=NOW,
    )
    assert evidence.verified_by == evidence.built_by
    person = PrincipalDTO(subject="owner", user_type="UNKNOWN", squads=["SALES"])
    assert person.squads == frozenset({"SALES"}) and person.agent is None


def test_agent_tasks_are_frozen_and_bounded():
    task = ReleaseTaskDTO(run_urn="run", products=["sales"], force=False)
    assert task.products == ("sales",)
    with pytest.raises(ValidationError):
        task.force = True
    with pytest.raises(ValidationError):
        ReleaseTaskDTO(run_urn="run", products=[], force=False, extra=1)

    build = RECORDS[BuildTaskDTO]
    assert BuildTaskDTO(**build).inputs == {"line_financials": OTHER}
    for changes in ({"inputs": {"line_financials": "lineitem"}}, {"product": "a b"}):
        with pytest.raises(ValidationError):
            BuildTaskDTO(**{**build, **changes})

    read = ReadTaskDTO(product="sales")
    assert (read.release_id, read.limit, read.offset) == (None, 100, 0)
    for refused in (
        {"limit": 1_001},
        {"limit": 0},
        {"offset": -1},
        {"offset": 9_901},
        {"release_id": "x"},
    ):
        with pytest.raises(ValidationError):
            ReadTaskDTO.model_validate({"product": "sales", **refused})


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (True, True),
        (False, False),
        (0, 0),
        (2**100, 2**100),
        (1.5, 1.5),
        ("", ""),
        ("EUROPE", "EUROPE"),
        (float("nan"), "nan"),
        (float("inf"), "inf"),
        (float("-inf"), "-inf"),
        (Decimal("12.3400"), "12.3400"),
        (Decimal(-5), "-5"),
        (Decimal("1E-7"), "0.0000001"),
        (date(2020, 2, 29), "2020-02-29"),
        (datetime(2020, 2, 29, 12, 34, 56, 789000), "2020-02-29T12:34:56.789000"),
        (datetime(2020, 1, 1, tzinfo=UTC), "2020-01-01T00:00:00+00:00"),
        (time(23, 59, 59), "23:59:59"),
        (b"abc", "616263"),
        (bytearray(b"\x00\xff"), "00ff"),
        (memoryview(b"\x01"), "01"),
        (UUID(int=1), "00000000-0000-0000-0000-000000000001"),
        ([Decimal("1.5"), None], ["1.5", None]),
        ((date(2020, 1, 1),), ["2020-01-01"]),
        ({"net": b"\x01"}, {"net": "01"}),
        ({date(2020, 1, 1): 1}, {"2020-01-01": 1}),
    ],
)
def test_row_values_are_json_safe(value, expected):
    converted = json_value(value)
    assert converted == expected and type(converted) is type(expected)


@pytest.mark.parametrize("value", [timedelta(days=1), object()])
def test_values_json_cannot_carry_are_refused(value):
    with pytest.raises(TypeError):
        json_value(value)


def test_rows_of_a_read_are_converted():
    with duckdb.connect() as connection:
        cursor = connection.execute(
            """
            SELECT 1::BIGINT, 12.3400::DECIMAL(24,4), DATE '1992-01-01', TIMESTAMP '1992-01-01 10:11:12',
                   TIME '01:02:03', 'ab'::BLOB, NULL, 2.5::DOUBLE, true, 'EUROPE',
                   date_trunc('month', DATE '1992-03-04'), [1.5::DECIMAL(3,1)]
            """
        )
        columns = [ColumnDTO(name=column[0], type=str(column[1])) for column in cursor.description]
        rows = cursor.fetchall()
    result = ReadResultDTO(
        product="sales",
        release_id=RELEASE,
        sequence=1,
        artifact_id=ARTIFACT,
        row_count=len(rows),
        columns=columns,
        rows=rows,
        limit=100,
        offset=0,
    )
    expected = [
        [1, "12.3400", "1992-01-01", "1992-01-01T10:11:12", "01:02:03", "6162", None, 2.5, True]
        + ["EUROPE", "1992-03-01", ["1.5"]]
    ]
    assert json.loads(json.dumps(result.rows, allow_nan=False)) == expected
    assert json.loads(result.model_dump_json())["rows"] == expected


def subclasses(cls) -> set[type]:
    return {cls, *(found for child in cls.__subclasses__() for found in subclasses(child))}


EXCEPTIONS = {
    errors.ContractError: (500, "CONTRACT_FAILED"),
    errors.PublicationError: (409, "PUBLICATION_REFUSED"),
    errors.StaleReleaseError: (409, "STALE_BASE"),
    errors.PlanError: (500, "BUILD_FAILED"),
    errors.FencedError: (503, "FENCED"),
    errors.SquadForbiddenError: (403, "SQUAD_FORBIDDEN"),
    errors.ForceForbiddenError: (403, "FORCE_FORBIDDEN"),
    errors.ProductNotFoundError: (404, "PRODUCT_NOT_FOUND"),
    errors.ReleaseNotFoundError: (404, "RELEASE_NOT_RETAINED"),
    errors.RunNotFoundError: (404, "RUN_NOT_FOUND"),
    errors.RunConflictError: (409, "RUN_IN_PROGRESS"),
    errors.IdempotencyMismatchError: (409, "IDEMPOTENCY_MISMATCH"),
    errors.NoReleaseError: (503, "NO_RELEASE"),
    errors.WarehouseBusyError: (503, "WAREHOUSE_BUSY"),
    errors.WarehouseUnavailableError: (503, "WAREHOUSE_UNAVAILABLE"),
    errors.StartupError: (503, "STARTUP_FAILED"),
}


def test_every_warehouse_exception_is_listed():
    assert subclasses(IWarehouseException) - {IWarehouseException} == set(EXCEPTIONS)
    assert issubclass(IWarehouseException, IAppException)
    assert issubclass(errors.StaleReleaseError, errors.PublicationError)
    assert issubclass(errors.IdempotencyMismatchError, errors.RunConflictError)


@pytest.mark.parametrize(("exception", "expected"), EXCEPTIONS.items(), ids=lambda value: str(value))
def test_the_detail_of_a_failure_never_reaches_a_response(exception, expected):
    args = (78,) if exception is errors.StartupError else ()
    failure = exception(*args, "secret detail about daily_region_sales")
    assert (failure.status_code, failure.key) == expected
    assert failure.code == failure.key and failure.entity == exception.__name__
    assert "secret detail" in str(failure) and failure.detail.startswith("secret detail")

    app = FastAPI()
    # The handler as the application registers it: an error of another family would be a plain 500.
    app.add_exception_handler(ExceptionLayer, handle_exception)

    @app.get("/failure")
    def fail():
        raise failure

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/failure")
    assert response.status_code == expected[0]
    body = response.json()
    assert body["responseKey"] == expected[1] and body["responseMessage"] == failure.message
    assert "secret" not in response.text


def test_a_refused_start_carries_its_exit_status():
    refused = errors.StartupError(75, "database is locked")
    assert refused.exit_status == 75 and str(refused).endswith(": database is locked")


def credential(number: int) -> AgentCredentialDTO:
    access = {"read": True, "write": False, "delete": False}
    return AgentCredentialDTO(key_hash=f"{number:064x}", access=access, tags=["PRODUCT"])


@pytest.mark.parametrize("agent", sorted(IN_PROCESS_AGENTS))
def test_in_process_agents_cannot_have_keys(agent):
    with pytest.raises(ValidationError, match="cannot have a key"):
        AgentConfigurationDTO(mcp_key_hash="f" * 64, agents={agent: credential(1)})


def test_builders_and_the_analyst_may_have_keys():
    external = [*SQUAD_BUILDER.values(), Agent.ANALYST]
    configured = AgentConfigurationDTO(
        mcp_key_hash="f" * 64, agents={agent: credential(n) for n, agent in enumerate(external)}
    )
    assert set(configured.agents) == set(external)


@pytest.fixture
def admin_client(tmp_path):
    # No warehouse is opened, so a permitted caller is answered 503 WAREHOUSE_UNAVAILABLE.
    app = create_app(Settings(local_directory=tmp_path), open_warehouse=False)
    with TestClient(app) as client:
        token = app.state.jwt.create_access_token("admin", user_type_code="ADMIN")
        client.headers.update({"authorization": f"Bearer {token}"})
        yield client


def test_contract(admin_client):
    schema = admin_client.get("/openapi.json").json()
    operations = [op["operationId"] for path in schema["paths"].values() for op in path.values()]
    assert APIDefinition.RELEASE_FETCH in APIS
    for api in APIS:
        assert operations.count(api.operation_id) == 1
        operation = schema["paths"][api.url][api.method.lower()]
        assert operation["security"]
        for status, response in operation["responses"].items():
            example = response["content"]["application/json"]["example"]
            (api.response_model if status == str(api.status_code) else Envelope[dict]).model_validate(example)
    # The release is read without a body or parameters.
    release = schema["paths"][APIDefinition.RELEASE_FETCH.url]["get"]
    assert "requestBody" not in release and not release.get("parameters")


@pytest.mark.parametrize(
    ("role", "expected"),
    [(None, 401), ("USER", 403), ("", 403), ("ADMIN", 503), ("ENGINEER", 503), ("ANALYST", 503)],
)
def test_identity(admin_client, role, expected):
    admin_client.headers.pop("authorization")
    if role is not None:
        token = admin_client.app.state.jwt.create_access_token("user", user_type_code=role)
        admin_client.headers.update({"authorization": f"Bearer {token}"})
    response = admin_client.get(APIDefinition.RELEASE_FETCH.url)
    assert response.status_code == expected, response.text
    if expected == 401:
        assert response.headers["www-authenticate"] == "Bearer"
    # Only a permitted caller reaches the operation.
    assert (response.json()["responseKey"] == "WAREHOUSE_UNAVAILABLE") == (expected == 503)


def test_wrong_token_type(admin_client):
    token = admin_client.app.state.jwt.create_refresh_token("admin", user_type_code="ADMIN")
    headers = {"authorization": f"Bearer {token}"}
    assert admin_client.get(APIDefinition.RELEASE_FETCH.url, headers=headers).status_code == 401


def test_the_token_says_whose_request_it_is(admin_client):
    # A repository narrows personal rows to the user and tenant in the request context, and narrows
    # nothing when no user is there.
    @admin_client.app.get("/probe")
    async def probe():
        return [get_request_context("user_urn"), get_request_context("tenant_urn")]

    token = admin_client.app.state.jwt.create_access_token("owner", user_type_code="ADMIN", tenant_urn="t")
    response = admin_client.get("/probe", headers={"authorization": f"Bearer {token}"})
    assert response.json() == ["owner", "t"], response.text


def test_the_application_holds_a_request_to_the_size_limits(monkeypatch, tmp_path):
    monkeypatch.setenv("PAYLOAD_MAX_BODY_BYTES", "4")
    app = create_app(Settings(local_directory=tmp_path), open_warehouse=False)
    url = APIDefinition.RELEASE_FETCH.url
    with TestClient(app) as client:
        # A body at the limit reaches sign-in. A larger one is refused before that.
        assert client.post(url, content=b"x" * 4).status_code == 401
        refused = client.post(url, content=b"x" * 5)
        assert refused.status_code == 413, refused.text
        assert refused.json()["responseKey"] == "PAYLOAD_TOO_LARGE"


def test_error_envelope(admin_client):
    # The operation takes no input, so a route with a path parameter stands in for the 422.
    @admin_client.app.get("/probe/{urn}")
    async def probe(urn: UUID):
        return urn

    url = APIDefinition.RELEASE_FETCH.url
    admin_client.headers["x-request-id"] = "sample-id"
    for response, status in [
        (admin_client.get("/probe/invalid"), 422),
        (admin_client.get("/missing"), 404),
        (admin_client.post(url), 405),
        (admin_client.get(url), 503),
    ]:
        assert response.status_code == status, response.text
        assert Envelope[dict].model_validate(response.json()).status == "FAILED"
        assert response.json()["transactionUrn"] == response.headers["x-transaction-urn"]
        assert response.json()["referenceUrn"] == response.headers["x-reference-urn"] == "sample-id"
        if status == 405:
            assert "GET" in response.headers["allow"]
        if status == 422:
            assert response.json()["errors"][0]["field"] == "path.urn"


def test_an_answer_carries_the_urns_of_its_request(admin_client):
    # Nothing opens a warehouse yet, so a stand-in service gives the operation something to answer with.
    class Published:
        async def run(self, request):
            return ReleaseFetchResponseDTO(id=RELEASE, sequence=1, published_at=NOW, artifacts={})

    admin_client.app.dependency_overrides[ServiceDependency(Service.RELEASE_FETCH)] = Published
    response = admin_client.get(APIDefinition.RELEASE_FETCH.url, headers={"x-request-id": "sample-id"})
    assert response.status_code == 200, response.text
    body = APIDefinition.RELEASE_FETCH.response_model.model_validate(response.json())
    assert body.reference_urn == response.headers["x-reference-urn"] == "sample-id"
    assert body.transaction_urn == response.headers["x-transaction-urn"] != "sample-id"
    assert (body.status, body.response_key) == ("SUCCESS", "RELEASE_FETCH_SUCCESS")
    assert body.data.id == RELEASE


def test_production_requires_settings(tmp_path):
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(environment="production")
    with pytest.raises(ValueError, match="separate"):
        Settings(environment="production", jwt_secret="x" * 48, refresh_secret="x" * 48)
    # Neither PostgreSQL nor a shared Redis is needed.
    Settings(
        environment="production",
        jwt_secret="x" * 48,
        refresh_secret="y" * 48,
        local_directory=tmp_path,
        warehouse_database=tmp_path / "warehouse.duckdb",
        warehouse_memory_limit="8GB",
    )


def test_missing_journeys(monkeypatch):
    monkeypatch.setattr(simulation, "JOURNEYS", ())
    assert simulation.Simulation().run(strict=True) == 1


def test_strict_mode_fails_on_an_operation_without_a_journey(monkeypatch, capsys):
    uncovered = APIDefinition.RELEASE_FETCH.model_copy(update={"operation_id": "uncovered"})
    monkeypatch.setattr("scripts.simulation.runner.APIS", (*APIS, uncovered))
    # Without strict mode it is only reported.
    assert simulation.Simulation().run() == 0
    assert simulation.Simulation().run(strict=True) == 1
    assert "Missing sample for uncovered" in capsys.readouterr().out


def test_no_live_configuration(monkeypatch):
    for key in ("MONGO_URL", "DATABASE_URL", "STORAGE_BUCKET", "REDIS_URL", "RATE_LIMIT_REDIS_URL"):
        monkeypatch.setenv(key, "invalid")
    monkeypatch.setenv("WAREHOUSE_CONFIG_DIR", "/nonexistent")
    # As in a fresh process: no configuration that was read earlier may be reused.
    monkeypatch.setattr(ConfigurationLayer, "_instances", {})
    monkeypatch.setattr(config_store, "_entries", None)
    monkeypatch.setattr(config_store, "_files", {})
    assert simulation.Simulation().run(strict=True) == 0
