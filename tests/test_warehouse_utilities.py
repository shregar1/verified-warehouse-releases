"""The domain of the warehouse: the declared products, the source they are built from and the utilities
that digest, plan, authorise, pin and report."""

import asyncio
import logging
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from functools import partial
from hashlib import sha256
from itertools import chain, combinations, product
from string import Formatter
from unittest.mock import patch

import duckdb
import pytest

from constants.layer.agent import IN_PROCESS_AGENTS, Agent
from constants.lookup.user_type import UserType
from constants.warehouse import SQUAD_BUILDER, ExitStatus, GateState, Squad
from constants.warehouse.product import PRODUCTS
from constants.warehouse.source import FIXTURE_SOURCE, TPCH_GENERATE, TPCH_PREPARE
from dtos.warehouse.principal import PrincipalDTO
from dtos.warehouse.product import ProductDTO
from dtos.warehouse.release import ReleaseDTO
from exceptions.app.warehouse.errors import (
    FencedError,
    ForceForbiddenError,
    NoReleaseError,
    PlanError,
    ReleaseNotFoundError,
    SquadForbiddenError,
    StartupError,
    WarehouseUnavailableError,
)
from exceptions.http import ForbiddenException, UnprocessableEntityException
from utilities.warehouse import (
    BuildEventsUtility,
    DigestUtility,
    EntitlementUtility,
    PinRegistry,
    PlanUtility,
    ReleaseIndex,
    WarehouseGateUtility,
)

SHARED = "line_financials"
SALES = "daily_region_sales"
SHIPPING = "daily_shipmode_performance"
REPORT = "monthly_commercial_summary"
# The TPC-H columns that the products read, with their TPC-H types. All are NOT NULL there.
TPCH_COLUMNS = {
    "region": {"r_regionkey": "INTEGER", "r_name": "VARCHAR"},
    "nation": {"n_nationkey": "INTEGER", "n_regionkey": "INTEGER"},
    "customer": {"c_custkey": "BIGINT", "c_nationkey": "INTEGER"},
    "orders": {"o_orderkey": "BIGINT", "o_custkey": "BIGINT", "o_orderdate": "DATE"},
    "lineitem": {
        "l_orderkey": "BIGINT",
        "l_linenumber": "BIGINT",
        "l_extendedprice": "DECIMAL(15,2)",
        "l_discount": "DECIMAL(15,2)",
        "l_shipdate": "DATE",
        "l_commitdate": "DATE",
        "l_receiptdate": "DATE",
        "l_shipmode": "VARCHAR",
    },
}
# Each product's artifact is a table of the product's own name, so these fill the placeholders.
ARTIFACTS = {name: name for name in PRODUCTS}


# The declared products


def test_the_registry_declares_the_four_products_and_their_squads():
    declared = {
        name: (item.name, item.squad, item.dependencies, item.grain) for name, item in PRODUCTS.items()
    }
    assert declared == {
        SHARED: (SHARED, Squad.SHARED_MODELS, (), ("order_id", "line_number")),
        SALES: (SALES, Squad.SALES, (SHARED,), ("order_date", "region")),
        SHIPPING: (SHIPPING, Squad.FULFILLMENT, (SHARED,), ("ship_date", "ship_mode")),
        REPORT: (REPORT, Squad.REPORTING, (SALES, SHIPPING), ("month",)),
    }


@pytest.mark.parametrize("name", list(PRODUCTS))
def test_the_sql_of_a_product_names_exactly_its_dependencies(name):
    fields = {field for _, field, _, _ in Formatter().parse(PRODUCTS[name].sql) if field is not None}
    assert fields == set(PRODUCTS[name].dependencies)
    assert "{" not in PRODUCTS[name].reference


# The fixture source


def source_database() -> duckdb.DuckDBPyConnection:
    """A database that holds the fixture source and nothing else, with no extension and no file access."""
    connection = duckdb.connect(
        config={
            "enable_external_access": False,
            "autoinstall_known_extensions": False,
            "autoload_known_extensions": False,
        }
    )
    for statement in FIXTURE_SOURCE:
        connection.execute(statement)
    return connection


def build(connection: duckdb.DuckDBPyConnection) -> None:
    for name in chain.from_iterable(PlanUtility().levels(PRODUCTS)):
        connection.execute(f"CREATE TABLE {name} AS {PRODUCTS[name].sql.format_map(ARTIFACTS)}")


@pytest.fixture(scope="module")
def warehouse():
    """The fixture source with every product built from it."""
    connection = source_database()
    build(connection)
    yield connection
    connection.close()


def rows(connection: duckdb.DuckDBPyConnection, query: str) -> list[tuple]:
    return connection.execute(query).fetchall()


def columns(connection: duckdb.DuckDBPyConnection, relation: str) -> list[tuple]:
    return rows(connection, f'SELECT column_name, column_type, "null" FROM (DESCRIBE {relation})')


def faults(connection: duckdb.DuckDBPyConnection, definition: ProductDTO, table: str) -> set[str]:
    """The checks that a table fails against its product, as the verifier makes them (design 4.2)."""
    expected = columns(connection, f"SELECT * FROM ({definition.reference})")
    if [column[:2] for column in columns(connection, table)] != [column[:2] for column in expected]:
        return {"schema"}
    found = set()
    grain = ", ".join(definition.grain)
    empty = " OR ".join(f"{column} IS NULL" for column in definition.grain)
    if rows(connection, f"SELECT 1 FROM {table} GROUP BY {grain} HAVING count(*) > 1 OR {empty} LIMIT 1"):
        found.add("grain")
    unexpected, missing = rows(
        connection,
        f"""
        WITH reference AS MATERIALIZED ({definition.reference})
        SELECT (SELECT count(*) FROM (SELECT * FROM {table} EXCEPT ALL SELECT * FROM reference)),
               (SELECT count(*) FROM (SELECT * FROM reference EXCEPT ALL SELECT * FROM {table}))
        """,
    )[0]
    if unexpected or missing:
        found.add("reconciliation")
    return found


@pytest.mark.parametrize("name, size", [(SHARED, 225), (SALES, 72), (SHIPPING, 169), (REPORT, 8)])
def test_each_product_reconciles_with_its_reference_on_the_fixture(warehouse, name, size):
    assert faults(warehouse, PRODUCTS[name], name) == set()
    assert rows(warehouse, f"SELECT count(*) FROM {name}") == [(size,)]


def test_every_reference_reads_only_the_source_tables():
    source = source_database()
    for definition in PRODUCTS.values():
        assert rows(source, definition.reference)


def test_the_fixture_output_spans_months_regions_and_ship_modes(warehouse):
    months = rows(warehouse, f"SELECT month, booked_net, shipped_lines FROM {REPORT} ORDER BY month")
    assert [month for month, _, _ in months] == [date(1994, 12, 1)] + [date(1995, m, 1) for m in range(1, 8)]
    # A month with sales and no shipments, and one with shipments and no sales: the months do not align.
    assert months[0][1] > 0 and months[0][2] == 0
    assert months[-1][1] == 0 and months[-1][2] > 0
    assert rows(warehouse, f"SELECT DISTINCT region FROM {SALES} ORDER BY 1") == [
        ("AFRICA",), ("AMERICA",), ("ASIA",), ("EUROPE",), ("MIDDLE EAST",)
    ]  # fmt: skip
    assert rows(warehouse, f"SELECT DISTINCT ship_mode FROM {SHIPPING} ORDER BY 1") == [
        ("AIR",), ("FOB",), ("MAIL",), ("RAIL",), ("REG AIR",), ("SHIP",), ("TRUCK",)
    ]  # fmt: skip


def test_the_fixture_makes_grouping_and_punctuality_matter(warehouse):
    # Groups of several lines, some on time and some late.
    assert rows(
        warehouse, f"SELECT count(*) > 20 FROM {SHIPPING} WHERE on_time_lines BETWEEN 1 AND lines - 1"
    ) == [(True,)]
    # Lines that arrive on the very day they were promised.
    assert rows(warehouse, "SELECT count(*) > 20 FROM lineitem WHERE l_receiptdate = l_commitdate") == [
        (True,)
    ]
    # Several orders on one day in one region.
    assert rows(
        warehouse,
        """
        SELECT count(*) > 10 FROM (
            SELECT 1 FROM orders JOIN customer ON o_custkey = c_custkey
            JOIN nation ON c_nationkey = n_nationkey GROUP BY o_orderdate, n_regionkey HAVING count(*) > 1
        )
        """,
    ) == [(True,)]


@pytest.mark.parametrize(
    "name, column", [(name, column) for name in (SHARED, SALES, SHIPPING) for column in PRODUCTS[name].grain]
)
def test_a_grain_without_one_of_its_columns_does_not_hold(warehouse, name, column):
    definition = PRODUCTS[name]
    shorter = definition.model_copy(update={"grain": tuple(c for c in definition.grain if c != column)})
    assert faults(warehouse, shorter, name) == {"grain"}


def swap(old: str, new: str):
    def change(sql: str) -> str:
        assert old in sql, f"the query has no {old!r} to change"
        return sql.replace(old, new)

    return change


def wrap(template: str):
    return lambda sql: template.format(sql=sql)


@pytest.mark.parametrize(
    "name, change, caught",
    [
        pytest.param(
            SALES, swap("sum(net) AS net", "sum(net) + 1 AS net"), {"reconciliation"}, id="plus-one"
        ),
        pytest.param(SALES, wrap("SELECT * EXCLUDE (region) FROM ({sql})"), {"schema"}, id="dropped-grain"),
        pytest.param(
            SHARED,
            wrap("SELECT * FROM ({sql}) UNION ALL (SELECT * FROM ({sql}) LIMIT 1)"),
            {"grain", "reconciliation"},
            id="duplicated-row",
        ),
        pytest.param(SHARED, wrap("SELECT * FROM ({sql}) OFFSET 1"), {"reconciliation"}, id="missing-row"),
        pytest.param(
            SHIPPING,
            wrap("SELECT * FROM ({sql}) UNION ALL SELECT DATE '2000-01-01', 'AIR', 1, 1"),
            {"reconciliation"},
            id="surplus-row",
        ),
        pytest.param(
            SALES,
            wrap("SELECT * REPLACE (NULL::DATE AS order_date) FROM ({sql})"),
            {"grain", "reconciliation"},
            id="null-grain",
        ),
        pytest.param(
            SHIPPING,
            wrap("SELECT * REPLACE (lines::INTEGER AS lines) FROM ({sql})"),
            {"schema"},
            id="retyped",
        ),
        pytest.param(REPORT, swap("0) AS booked_net", "0) AS net_booked"), {"schema"}, id="renamed-column"),
        pytest.param(
            SHARED, swap(">= l_receiptdate", "> l_receiptdate"), {"reconciliation"}, id="same-day-late"
        ),
        pytest.param(
            SHARED,
            swap("l_extendedprice * (1 - l_discount)", "l_extendedprice"),
            {"reconciliation"},
            id="no-discount",
        ),
        pytest.param(
            SALES,
            swap("c_nationkey = n_nationkey", "c_custkey = n_nationkey"),
            {"reconciliation"},
            id="wrong-join",
        ),
        pytest.param(
            SALES,
            swap("count(*) AS lines", "count(DISTINCT order_id) AS lines"),
            {"reconciliation"},
            id="orders-counted-as-lines",
        ),
        pytest.param(
            SHIPPING, swap("countif(on_time)", "count(*)"), {"reconciliation"}, id="late-lines-on-time"
        ),
        pytest.param(REPORT, swap("FULL JOIN", "JOIN"), {"reconciliation"}, id="inner-join"),
        pytest.param(
            REPORT,
            swap("coalesce(booked_net, 0) AS booked_net", "booked_net"),
            {"reconciliation"},
            id="unknown-sales",
        ),
    ],
)
def test_the_fixture_catches_a_wrong_definition(warehouse, name, change, caught):
    warehouse.execute("BEGIN")
    try:
        warehouse.execute(f"CREATE TABLE mutant AS {change(PRODUCTS[name].sql).format_map(ARTIFACTS)}")
        assert faults(warehouse, PRODUCTS[name], "mutant") == caught
    finally:
        warehouse.execute("ROLLBACK")


@pytest.mark.parametrize("table", list(TPCH_COLUMNS))
def test_the_fixture_columns_are_those_of_tpch(warehouse, table):
    assert columns(warehouse, table) == [(name, kind, "NO") for name, kind in TPCH_COLUMNS[table].items()]


def test_the_fixture_source_creates_the_same_rows_every_time(warehouse):
    other = source_database()
    for table in TPCH_COLUMNS:
        query = f"SELECT * FROM {table} ORDER BY ALL"
        assert rows(other, query) == rows(warehouse, query)


# The TPCH source


def test_the_text_of_the_tpch_statements():
    # Only their text: to run them needs the extension, which not every machine has (design 10), so what
    # they do is not tested here. The generating statement takes the scale as its one parameter.
    assert TPCH_PREPARE == ("INSTALL tpch", "LOAD tpch")
    assert TPCH_GENERATE == "CALL dbgen(sf = ?)"


# DigestUtility


def test_canonical_json_sorts_keys_and_takes_a_manifest():
    manifest = release(1, {"b": artifact(2), "a": artifact(1)}).artifacts
    assert DigestUtility().canonical_json({"z": [1, "é"], "y": manifest}) == (
        f'{{"y":{{"a":"{artifact(1)}","b":"{artifact(2)}"}},"z":[1,"\\u00e9"]}}'
    )
    with pytest.raises(TypeError):
        DigestUtility().canonical_json({"squads": {Squad.SALES}})


def test_a_digest_is_the_sha256_of_the_canonical_json():
    assert DigestUtility().digest({"b": 1, "a": 2}) == sha256(b'{"a":2,"b":1}').hexdigest()


def test_a_contract_digests_the_four_parts_of_a_definition():
    definition = ProductDTO(
        name="totals",
        squad=Squad.SALES,
        dependencies=(SHARED,),
        grain=("month",),
        sql="SELECT 1",
        reference="SELECT 2",
    )
    text = '{"dependencies":["line_financials"],"grain":["month"],"reference":"SELECT 2","sql":"SELECT 1"}'
    assert DigestUtility().contract(definition) == sha256(text.encode()).hexdigest()


def test_contract_changes_with_every_part_of_a_definition():
    digest = DigestUtility()
    definition = PRODUCTS[REPORT]
    changes = {
        "sql": definition.sql + " ",
        "reference": definition.reference + " ",
        "grain": (*definition.grain, "x"),
        "dependencies": (*definition.dependencies, "x"),
    }
    for part, value in changes.items():
        assert digest.contract(definition.model_copy(update={part: value})) != digest.contract(definition), (
            part
        )
    moved = definition.model_copy(update={"squad": Squad.SALES})
    assert digest.contract(moved) == digest.contract(definition)


# PlanUtility


def test_the_products_are_planned_in_dependency_levels():
    plan = ((SHARED,), (SALES, SHIPPING), (REPORT,))
    assert PlanUtility().levels(PRODUCTS) == plan
    assert PlanUtility().levels(dict(reversed(PRODUCTS.items()))) == plan


@pytest.mark.parametrize(
    "name, dependencies",
    [(SHARED, (REPORT,)), (SHARED, (SHARED,)), (SHARED, ("unknown",)), (SALES, (REPORT,))],
)
def test_a_cycle_or_an_unknown_dependency_is_refused(name, dependencies):
    broken = PRODUCTS[name].model_copy(update={"dependencies": dependencies})
    with patch.dict(PRODUCTS, {name: broken}), pytest.raises(PlanError) as refused:
        PlanUtility().levels(PRODUCTS)
    assert refused.value.detail == "Cycle or unknown dependency"


def test_planning_follows_the_products_that_are_declared_at_the_time():
    with patch.dict(PRODUCTS, {name: PRODUCTS[name] for name in (SHARED, SALES)}, clear=True):
        assert PlanUtility().levels(PRODUCTS) == ((SHARED,), (SALES,))


# EntitlementUtility


def person(user_type: str, *squads: str, agent: str | None = None) -> PrincipalDTO:
    return PrincipalDTO(subject="urn:user:1", user_type=user_type, agent=agent, squads=frozenset(squads))


RULES = EntitlementUtility()
# A product of each squad.
OWN_PRODUCT = {
    Squad.SHARED_MODELS: SHARED,
    Squad.SALES: SALES,
    Squad.FULFILLMENT: SHIPPING,
    Squad.REPORTING: REPORT,
}


def people(squad: str) -> tuple[PrincipalDTO, ...]:
    """The columns of the authorization matrix (design 9.2), with the engineer and the builder agent of
    one squad."""
    builder = SQUAD_BUILDER[squad]
    return (
        person(UserType.ADMIN),
        person(UserType.ENGINEER, squad),
        person(UserType.ANALYST),
        person(UserType.ADMIN, agent=builder),
        person(UserType.ENGINEER, squad, agent=builder),
        person(UserType.ANALYST, squad, agent=builder),
        person(UserType.ADMIN, agent=Agent.ANALYST),
        person(UserType.ENGINEER, squad, agent=Agent.ANALYST),
        person(UserType.ANALYST, agent=Agent.ANALYST),
    )


def operations(squad: str) -> dict[str, Callable[[PrincipalDTO], object]]:
    """The rows of the matrix for one squad. The other squad's product is that of the next squad."""
    names = list(OWN_PRODUCT.values())
    own = OWN_PRODUCT[squad]
    other = names[(names.index(own) + 1) % len(names)]
    return {
        "read": lambda who: RULES.authorise_read(who),
        "run-own-squad": lambda who: RULES.authorise(who, [own], False),
        "run-other-squad": lambda who: RULES.authorise(who, [other], False),
        "run-forced": lambda who: RULES.authorise(who, [own], True),
        "run-every-product": lambda who: RULES.authorise(who, [], False),
        "run-two-squads": lambda who: RULES.authorise(who, [own, other], False),
        "see-runs": lambda who: RULES.visible_squads(who),
        "maintenance": lambda who: RULES.authorise_maintenance(who),
    }


OPERATIONS = operations(Squad.SALES)
# A value is what the rule returns; an exception type is how it refuses. OWN is the squad of the engineer
# and the builder, ONLY_OWN the set that holds it alone. A run of an administrator without an agent
# belongs to no squad (design 6.4), and such a person sees every run: both are None.
YES, NO, SQUAD, FORCE = None, ForbiddenException, SquadForbiddenError, ForceForbiddenError
OWN, ONLY_OWN = "own squad", "only the own squad"
MATRIX = {
    #  people: admin, engineer, analyst
    #  builder agent for: admin, engineer, analyst
    #  analyst agent for: admin, engineer, analyst
    "read": (YES, YES, YES, YES, YES, YES, YES, YES, YES),
    "run-own-squad": (None, OWN, NO, OWN, OWN, NO, NO, NO, NO),
    "run-other-squad": (None, SQUAD, NO, SQUAD, SQUAD, NO, NO, NO, NO),
    "run-forced": (None, FORCE, NO, FORCE, FORCE, NO, NO, NO, NO),
    "run-every-product": (None, SQUAD, NO, SQUAD, SQUAD, NO, NO, NO, NO),
    "run-two-squads": (None, SQUAD, NO, SQUAD, SQUAD, NO, NO, NO, NO),
    "see-runs": (None, ONLY_OWN, NO, ONLY_OWN, ONLY_OWN, NO, NO, NO, NO),
    "maintenance": (YES, NO, NO, NO, NO, NO, NO, NO, NO),
}


@pytest.mark.parametrize("column", range(len(MATRIX["read"])))
@pytest.mark.parametrize("operation", list(OPERATIONS))
@pytest.mark.parametrize("squad", list(SQUAD_BUILDER))
def test_every_cell_of_the_authorization_matrix(squad, operation, column):
    who, outcome = people(squad)[column], MATRIX[operation][column]
    rule = operations(squad)[operation]
    if isinstance(outcome, type):
        with pytest.raises(outcome):
            rule(who)
    else:
        assert rule(who) == {OWN: squad, ONLY_OWN: frozenset({squad})}.get(outcome, outcome)


@pytest.mark.parametrize("squad, agent", list(SQUAD_BUILDER.items()))
def test_a_builder_agent_builds_only_for_its_own_squad(squad, agent):
    for name, definition in PRODUCTS.items():
        for who in (
            person(UserType.ADMIN, agent=agent),
            person(UserType.ENGINEER, *SQUAD_BUILDER, agent=agent),
        ):
            if definition.squad == squad:
                assert RULES.authorise(who, [name], False) == squad
            else:
                with pytest.raises(SquadForbiddenError):
                    RULES.authorise(who, [name], False)


def test_a_squad_claim_that_disagrees_with_the_agent_gets_nothing():
    mistaken = person(UserType.ENGINEER, Squad.SALES, agent=Agent.FULFILLMENT_BUILDER)
    for name in (SHIPPING, SALES):
        with pytest.raises(SquadForbiddenError):
            RULES.authorise(mistaken, [name], False)
    assert RULES.visible_squads(mistaken) == frozenset()
    both = person(UserType.ENGINEER, Squad.SALES, Squad.FULFILLMENT, agent=Agent.FULFILLMENT_BUILDER)
    assert RULES.authorise(both, [SHIPPING], False) == Squad.FULFILLMENT
    with pytest.raises(SquadForbiddenError):
        RULES.authorise(both, [SALES], False)
    assert RULES.visible_squads(both) == {Squad.FULFILLMENT}


def test_an_engineer_runs_the_products_of_one_squad_at_a_time():
    both = person(UserType.ENGINEER, Squad.SALES, Squad.FULFILLMENT, "MARKETING")
    assert RULES.authorise(both, [SHIPPING], False) == Squad.FULFILLMENT
    for names in ([SALES, SHIPPING], []):
        with pytest.raises(SquadForbiddenError) as refused:
            RULES.authorise(both, names, False)
        assert refused.value.detail == "Name products of exactly one squad"
    assert RULES.visible_squads(both) == {Squad.SALES, Squad.FULFILLMENT}
    nobody = person(UserType.ENGINEER)
    with pytest.raises(SquadForbiddenError):
        RULES.authorise(nobody, [SALES], False)
    assert RULES.visible_squads(nobody) == frozenset()


def test_an_administrator_alone_may_ask_for_anything():
    admin = person(UserType.ADMIN)
    assert RULES.authorise(admin, [], True) is None
    assert RULES.authorise(admin, list(PRODUCTS), True) is None
    # Also for products of one squad: the run is then not that squad's, and only administrators see it.
    assert RULES.authorise(admin, [REPORT], True) is None


@pytest.mark.parametrize(
    "stranger",
    [
        person("USER", *SQUAD_BUILDER),
        person("", *SQUAD_BUILDER),
        person(UserType.ADMIN, agent="SOMEONE"),
        person(UserType.ADMIN, agent=""),
        *(person(UserType.ADMIN, agent=agent) for agent in sorted(IN_PROCESS_AGENTS)),
        # An unknown user type gets nothing through the agents that a known one may work through either.
        *(person("USER", *SQUAD_BUILDER, agent=agent) for agent in (Agent.ANALYST, *SQUAD_BUILDER.values())),
    ],
    ids=lambda who: f"{who.user_type}-{who.agent}",
)
def test_what_the_rules_do_not_know_is_refused(stranger):
    for operation in OPERATIONS.values():
        with pytest.raises(ForbiddenException):
            operation(stranger)


def test_nothing_is_granted_beyond_the_rules():
    agents = [None, *sorted(set(SQUAD_BUILDER.values()) | IN_PROCESS_AGENTS), Agent.ANALYST, "SOMEONE"]
    claims = [frozenset(c) for size in (0, 1, 2) for c in combinations(SQUAD_BUILDER, size)]
    requests = [[], *([name] for name in PRODUCTS), [SALES, SHIPPING], [SHARED, SHARED]]
    user_types = (UserType.ADMIN, UserType.ENGINEER, UserType.ANALYST, "USER")
    granted = 0
    for user_type, agent, claim, names, force in product(user_types, agents, claims, requests, (False, True)):
        who = person(user_type, *claim, agent=agent)
        try:
            squad = RULES.authorise(who, names, force)
        except (ForbiddenException, SquadForbiddenError, ForceForbiddenError):
            continue
        granted += 1
        assert user_type in (UserType.ADMIN, UserType.ENGINEER)
        assert agent is None or agent in SQUAD_BUILDER.values()
        if user_type == UserType.ADMIN and agent is None:
            assert squad is None
            continue
        assert not force
        assert {PRODUCTS[name].squad for name in names} == {squad}
        assert user_type == UserType.ADMIN or squad in claim
        assert agent is None or SQUAD_BUILDER[squad] == agent
    assert granted > 100


def test_entitlement_reads_the_declared_products_at_call_time():
    engineer = person(UserType.ENGINEER, Squad.SALES)
    moved = PRODUCTS[SALES].model_copy(update={"squad": Squad.REPORTING})
    with patch.dict(PRODUCTS, {SALES: moved}), pytest.raises(SquadForbiddenError):
        RULES.authorise(engineer, [SALES], False)
    assert RULES.authorise(engineer, [SALES], False) == Squad.SALES


@pytest.mark.parametrize(
    "who",
    [
        person(UserType.ADMIN),
        person(UserType.ADMIN, agent=Agent.SALES_BUILDER),
        person(UserType.ENGINEER, Squad.SALES),
    ],
    ids=["admin", "admin-through-a-builder", "engineer"],
)
def test_a_run_that_names_an_unknown_product_is_unprocessable(who):
    # The name comes in the body of the run request, so it is answered 422 and not 404 (design 6.1).
    for names in (["no_such_product"], [SALES, "no_such_product"]):
        with pytest.raises(UnprocessableEntityException) as refused:
            RULES.authorise(who, names, False)
        assert (refused.value.status_code, refused.value.message) == (422, "Product not found")


# WarehouseGateUtility, ReleaseIndex and PinRegistry


def artifact(number: int) -> str:
    return f"artifact_{number:032x}"


def release(sequence: int, manifest: dict[str, str] | None = None) -> ReleaseDTO:
    return ReleaseDTO(
        id=f"{sequence:032x}",
        sequence=sequence,
        artifacts=manifest if manifest is not None else {SHARED: artifact(sequence)},
        published_at=datetime(2026, 1, 1),
    )


R1, R2, R3 = release(1), release(2), release(3)


def loaded_gate(*releases: ReleaseDTO) -> WarehouseGateUtility:
    gate = WarehouseGateUtility()
    gate.load(releases or (R1,), (releases or (R1,))[-1].id)
    return gate


def test_a_new_gate_is_starting_with_an_identity_of_its_own():
    gate, other = WarehouseGateUtility(), WarehouseGateUtility()
    assert (gate.state, gate.epoch, gate.pin_count, gate.active_release()) == (GateState.STARTING, 0, 0, None)
    assert re.fullmatch("[0-9a-f]{32}", gate.boot_id)
    assert gate.boot_id != other.boot_id


def test_the_gate_serves_only_while_it_is_active():
    gate = WarehouseGateUtility()
    with pytest.raises(WarehouseUnavailableError):
        gate.require_active()
    gate.activate()
    assert gate.state == GateState.ACTIVE
    gate.require_active()
    gate.fence()
    gate.activate()
    assert gate.state == GateState.FENCED
    with pytest.raises(FencedError):
        gate.require_active()
    gate.stop()
    gate.activate()
    assert gate.state == GateState.STOPPING
    with pytest.raises(WarehouseUnavailableError):
        gate.require_active()


def test_the_gate_holds_the_releases_and_the_pointer_it_was_loaded_with():
    gate = WarehouseGateUtility()
    gate.load([R1, R2], R2.id)
    assert gate.active_release() == R2
    with gate.pinned() as active, gate.pinned(R1.id) as older:
        assert (active, older) == (R2, R1)


def test_a_pointer_that_names_no_loaded_release_refuses_the_start():
    gate = loaded_gate(R1)
    with pytest.raises(StartupError) as refused:
        gate.load([R2], R3.id)
    assert refused.value.exit_status == ExitStatus.CONFIGURATION
    assert gate.active_release() == R1


def test_a_read_before_the_first_release_is_refused():
    gate = WarehouseGateUtility()
    gate.load([], None)
    for release_id in (None, R1.id):
        with pytest.raises(NoReleaseError), gate.pinned(release_id):
            pass
    assert gate.pin_count == 0


def test_a_release_that_is_not_retained_cannot_be_pinned():
    gate = loaded_gate(R1)
    with pytest.raises(ReleaseNotFoundError), gate.pinned(R2.id):
        pass
    assert gate.pin_count == 0


def test_a_pin_is_dropped_however_the_block_ends():
    gate = loaded_gate(R1, R2)
    with pytest.raises(ZeroDivisionError), gate.pinned(R1.id):
        assert gate.pin_count == 1
        1 / 0  # noqa: B018
    assert gate.pin_count == 0

    async def cancelled_read():
        entered = asyncio.Event()

        async def read():
            with gate.pinned(R1.id):
                entered.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(read())
        await asyncio.wait_for(entered.wait(), 10)
        assert gate.pin_count == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancelled_read())
    assert gate.pin_count == 0
    assert gate.retain().retired == (R1.id,)


def test_retain_keeps_the_active_release_the_pinned_ones_and_the_candidates():
    shared_between = release(3, {SHARED: artifact(3), SALES: artifact(2)})
    gate = loaded_gate(R1, R2, shared_between)
    gate.pin_candidate("urn:run:1", artifact(9))
    with gate.pinned(R1.id), gate.pinned(R1.id):
        kept = gate.retain()
        assert kept.releases == {R1.id, R3.id}
        assert kept.artifacts == {artifact(1), artifact(2), artifact(3), artifact(9)}
        assert kept.retired == (R2.id,)
        with gate.pinned(R1.id):
            assert gate.retain().retired == ()
        # Two readers of the oldest release are still there after the third has left.
        assert gate.retain().releases == {R1.id, R3.id}
        with pytest.raises(ReleaseNotFoundError), gate.pinned(R2.id):
            pass
    kept = gate.retain()
    assert kept == (frozenset({R3.id}), frozenset({artifact(2), artifact(3), artifact(9)}), (R1.id,))


def test_candidate_pins_belong_to_their_run():
    gate = loaded_gate(R1)
    gate.pin_candidate("urn:run:1", artifact(5))
    gate.pin_candidate("urn:run:1", artifact(6))
    gate.pin_candidate("urn:run:2", artifact(7))
    assert gate.pin_count == 3
    assert gate.retain().artifacts == {artifact(1), artifact(5), artifact(6), artifact(7)}
    gate.drop_candidates("urn:run:1")
    gate.drop_candidates("urn:run:never")
    assert gate.pin_count == 1
    assert gate.retain().artifacts == {artifact(1), artifact(7)}


def test_publish_makes_the_release_active_and_drops_the_pins_of_its_run():
    gate = WarehouseGateUtility()
    gate.pin_candidate("urn:run:1", artifact(1))
    assert gate.publish(R1, "urn:run:1") is None
    assert (gate.active_release(), gate.pin_count) == (R1, 0)
    gate.pin_candidate("urn:run:2", artifact(2))
    gate.pin_candidate("urn:run:3", artifact(3))
    assert gate.publish(R2, "urn:run:2") == R1
    assert (gate.active_release(), gate.pin_count) == (R2, 1)
    # The replaced release stays readable until a prune retires it.
    with gate.pinned(R1.id) as replaced:
        assert replaced == R1
    assert gate.retain() == (frozenset({R2.id}), frozenset({artifact(2), artifact(3)}), (R1.id,))


def test_the_index_shrinks_to_the_active_release_and_the_pinned_ones():
    index = ReleaseIndex()
    index.load([R1, R2, R3], R3.id)
    assert index.shrink(frozenset({R1.id, "0" * 32})) == (R2.id,)
    assert list(index) == [R1, R3]
    assert (index.active, index.get(R2.id)) == (R3, None)
    assert index.shrink(frozenset()) == (R1.id,)
    assert list(index) == [R3]


def test_the_registry_counts_readers_and_refuses_an_unmatched_release():
    pins = PinRegistry()
    pins.pin_release(R1.id)
    pins.pin_release(R1.id)
    pins.pin_candidate("urn:run:1", artifact(1))
    assert (pins.releases(), pins.candidates(), len(pins)) == ({R1.id}, {artifact(1)}, 3)
    pins.unpin_release(R1.id)
    assert pins.releases() == {R1.id}
    pins.unpin_release(R1.id)
    assert pins.releases() == frozenset()
    with pytest.raises(ValueError, match="No reader pins"):
        pins.unpin_release(R1.id)


# The pin lock, which publication, prune and the readers that pin a release take (design 4.3 to 4.5)


class SpyLock:
    """Stands in for the pin lock. Reentrant like it, it counts how often it is taken, knows how deeply
    it is held, and lets another operation in the first time that it is let go."""

    def __init__(self, meanwhile: Callable[[], object] | None = None) -> None:
        self._lock = threading.RLock()
        self._meanwhile = meanwhile
        self.depth = 0
        self.holds = 0

    def __enter__(self) -> None:
        self._lock.acquire()
        self.holds += not self.depth
        self.depth += 1

    def __exit__(self, *raised: object) -> None:
        self.depth -= 1
        self._lock.release()
        if not self.depth and self._meanwhile:
            meanwhile, self._meanwhile = self._meanwhile, None
            meanwhile()


def guarded(attribute: str) -> property:
    """An attribute that a watched gate reads and writes only under its pin lock."""

    def read(gate):
        assert not gate.watched or gate.pin_lock.depth, f"{attribute} read without the pin lock"
        return vars(gate)[attribute]

    def write(gate, value):
        assert not gate.watched or gate.pin_lock.depth, f"{attribute} written without the pin lock"
        vars(gate)[attribute] = value

    return property(read, write)


class WatchedGate(WarehouseGateUtility):
    watched = False
    _index = guarded("_index")
    _pins = guarded("_pins")
    _state = guarded("_state")


def entered(block):
    """Take a reader's pin and return the block that holds it. A block that is dropped unpins."""
    block.__enter__()
    return block


# Each prepares a gate and returns the one call on it that is then watched.
GATE_OPERATIONS = {
    "load": lambda gate: partial(gate.load, [R1], R1.id),
    "active_release": lambda gate: gate.active_release,
    "pin": lambda gate: gate.pinned().__enter__,
    "unpin": lambda gate: partial(entered(gate.pinned()).__exit__, None, None, None),
    "pin_candidate": lambda gate: partial(gate.pin_candidate, "urn:run:1", artifact(1)),
    "drop_candidates": lambda gate: partial(gate.drop_candidates, "urn:run:1"),
    "publish": lambda gate: partial(gate.publish, R2, "urn:run:1"),
    "retain": lambda gate: gate.retain,
    "pin_count": lambda gate: partial(getattr, gate, "pin_count"),
    "activate": lambda gate: gate.activate,
    "fence": lambda gate: gate.fence,
    "stop": lambda gate: gate.stop,
}


@pytest.mark.parametrize("name", list(GATE_OPERATIONS))
def test_each_operation_of_the_gate_is_one_hold_of_the_pin_lock(name):
    gate = WatchedGate()
    gate.load([R1], R1.id)
    call = GATE_OPERATIONS[name](gate)
    # The guards go by name, so these must be the names that the gate uses.
    assert {"_index", "_pins", "_state"} <= vars(gate).keys()
    gate.pin_lock, gate.watched = SpyLock(), True
    call()
    assert gate.pin_lock.holds == 1


@pytest.mark.parametrize("wanted", [None, R1.id], ids=["the-active-release", "a-named-release"])
def test_a_prune_cannot_retire_a_release_that_a_reader_is_pinning(wanted):
    gate = loaded_gate(R1, R2)

    def publish_and_prune():
        gate.publish(R3, "urn:run:1")
        gate.retain()

    # They arrive as soon as the reader first lets the lock go, and its pin must be there by then.
    gate.pin_lock = SpyLock(meanwhile=publish_and_prune)
    with gate.pinned(wanted) as held:
        assert gate.active_release() == R3
        assert held.id in gate.retain().releases


def test_a_reader_cannot_pin_a_release_that_a_prune_is_retiring():
    gate = loaded_gate(R1, R2)
    readers = []

    def read_the_older_release():
        try:
            readers.append(entered(gate.pinned(R1.id)))
        except ReleaseNotFoundError:
            readers.append(None)

    # The reader arrives as soon as the prune first lets the lock go. The release has gone by then.
    gate.pin_lock = SpyLock(meanwhile=read_the_older_release)
    assert gate.retain().retired == (R1.id,)
    assert readers == [None]


def test_the_pin_lock_shuts_out_other_threads_and_lets_its_holder_take_it_again():
    lock = WarehouseGateUtility().pin_lock

    def take() -> bool:
        taken = lock.acquire(blocking=False)
        if taken:
            lock.release()
        return taken

    with ThreadPoolExecutor(max_workers=1) as another_thread:
        assert another_thread.submit(take).result(timeout=10)
        with lock:
            assert take()
            assert not another_thread.submit(take).result(timeout=10)


# BuildEventsUtility


def test_the_build_lines_keep_the_format_of_the_prototype():
    lines = []
    events = BuildEventsUtility(sink=lines.append)
    with patch("utilities.warehouse.events.monotonic", return_value=12.5):
        events.started(PRODUCTS[SHARED])
        events.verified(PRODUCTS[SALES], artifact(1), 12_345)
    assert lines == [
        "START 12.500 Shared models: line_financials",
        f"VERIFIED 12.500 daily_region_sales {artifact(1)} (12,345 rows)",
    ]


def test_build_lines_go_to_the_warehouse_logger(caplog):
    caplog.set_level(logging.INFO, logger="warehouse")
    BuildEventsUtility().started(PRODUCTS[SALES])
    [record] = caplog.records
    assert (record.name, record.levelno) == ("warehouse", logging.INFO)
    assert record.getMessage().endswith("Sales: daily_region_sales")


def test_what_a_sink_raises_reaches_the_caller():
    def interrupt(line):
        raise InterruptedError(line)

    events = BuildEventsUtility(sink=interrupt)
    with pytest.raises(InterruptedError, match="START"):
        events.started(PRODUCTS[SHARED])
    with pytest.raises(InterruptedError, match="VERIFIED"):
        events.verified(PRODUCTS[SHARED], artifact(1), 1)
