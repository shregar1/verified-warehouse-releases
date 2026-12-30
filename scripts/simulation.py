"""Replay warehouse API journeys against an isolated, legacy SF0.01 release.

Run python -m scripts.simulation from the repository root.

Class:
    SimulationRunner: Define simulation runner behavior for IScript.

Method:
    refreshes(seed) (Iterator): Generate reproducible product selections for the simulation seed.
    simulation_client() (Iterator): Return simulation client.
    check(label, actual, expected) (None): Check simulation.
    main() (Any): Run the simulation command using the supplied command-line options.

Var:
    SHIP (str): Named value for ship.
    IMPACT (dict): Named value for impact.

Example:
    >>> from scripts.simulation import SimulationRunner
    >>> from inspect import signature
    >>> 'name' in signature(SimulationRunner.request).parameters
    True
"""
import os
import random
import secrets
import shlex
from contextlib import closing, contextmanager
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.routing import APIRoute

from app import Application
from scripts.abstraction import IScript
from scripts.client import ReferenceClient as TestClient
from scripts.demo import REPORT, SALES, SHARED
from services.warehouse import Warehouse

SHIP = "daily_shipmode_performance"
# Independent of the coordinator's graph traversal so a missing rebuild is observable.
IMPACT = {
    SHARED: {SHARED, SALES, SHIP, REPORT},
    SALES: {SALES, REPORT},
    SHIP: {SHIP, REPORT},
    REPORT: {REPORT},
}


def refreshes(seed):
    """Generate reproducible product selections for the simulation seed.

    Args:
        seed (Any): Seed for a repeatable simulation.

    Returns:
        Iterator: Values yielded during refreshes.

    Raises:
        None.
    """
    yield "upgrade", [REPORT]
    yield "repeat", [REPORT]
    yield "duplicate", [REPORT, REPORT]
    yield "empty", []
    for name in (SALES, SHIP, SHARED):
        yield "targeted", [name]
    # Replay the original numeric seed 42 as well as Meridian-style text seeds.
    try:
        seed = int(seed)
    except ValueError:
        pass
    rng = random.Random(seed)
    for index in range(20):
        yield f"generated {index + 1}", rng.choices(list(IMPACT), k=rng.randrange(5))


@contextmanager
def simulation_client():
    """Return simulation client.

    Args:
        None.

    Returns:
        Iterator: Values yielded during simulation client.

    Raises:
        None.
    """
    with TemporaryDirectory() as folder:
        path = Path(folder) / "simulation.duckdb"
        with closing(Warehouse(path, 0.01)) as warehouse:
            warehouse.publish(warehouse.build(warehouse.active(), ()))
            # Reproduce the catalog from before definition-based contract IDs.
            with warehouse.connection() as connection:
                warehouse.candidates.simulate_legacy_contracts(connection)
        with closing(Warehouse(path, 0.01)) as warehouse:
            # Model spaced requests without sleeping or relaxing the production budgets.
            app = Application(warehouse, "reader", "operator", clock=count(step=10).__next__)
            with TestClient(app, headers={"Authorization": "Bearer operator"}) as client:
                yield client


def check(label, actual, expected):
    """Check simulation.

    Args:
        label (Any): Display label.
        actual (Any): Actual.
        expected (Any): Expected.

    Returns:
        None.

    Raises:
        AssertionError: Label: expected expected, got actual.
    """
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


class SimulationRunner(IScript):
    """Define simulation runner behavior for IScript.

    Attributes:
        client (Any): Client used to communicate with the underlying service.
        called (set): Called.
        passed (int): Passed.
        case (str): Case.

    Methods:
        request(name, method, path, *, status=200, **kwargs) (Iterator): Request simulation runner.
        journey(seed) (None): Process journey for SimulationRunner.
        run(seed) (int): Run the simulation runner operation.

    Example:
        >>> from scripts.simulation import SimulationRunner
        >>> from inspect import signature
        >>> 'name' in signature(SimulationRunner.request).parameters
        True
    """

    def __init__(self, client):
        """Initialize SimulationRunner with client.

        Args:
            client (Any): Client used to communicate with the underlying service.

        Returns:
            None.

        Raises:
            None.
        """
        self.client = client
        self.called = set()
        self.passed = 0
        self.case = "setup"

    @contextmanager
    def request(self, name, method, path, *, status=200, **kwargs):
        """Request simulation runner.

        Args:
            name (Any): Name that identifies the requested item.
            method (str): HTTP verb for the operation.
            path (str | Path): Location of the target resource.
            status (int): Outcome or current state of the operation.
            kwargs (dict): Additional keyword arguments.

        Returns:
            Iterator: Values yielded during request.

        Raises:
            None.
        """
        self.case = f"{name}: {method} {path}"
        response = self.client.request(method, path, **kwargs)
        check("status", response.status_code, status)
        body = response.json()
        check("envelope status", body["status"], "SUCCESS" if status < 400 else "FAILED")
        check("transaction URN", body["transactionUrn"], response.headers["x-transaction-urn"])
        check("client reference", response.headers["x-reference-id"], response.request.headers["x-reference-id"])
        check("transaction ID", response.headers["x-transaction-id"], body["transactionUrn"])
        check("reference URN", body["referenceUrn"], response.headers["x-reference-urn"])
        yield body["data"]
        self.called.add((method, response.request.url.path))
        self.passed += 1
        print(f"PASS {self.case}")

    def journey(self, seed):
        """Process journey for SimulationRunner.

        Args:
            seed (Any): Seed for a repeatable simulation.

        Returns:
            None.

        Raises:
            AssertionError: Refresh reused the release ID.
        """
        with self.request("baseline", "GET", "/release") as previous:
            check("artifacts", set(previous["artifacts"]), set(IMPACT))
        with self.request("health", "GET", "/health") as health:
            check("health", health["status"], "ok")
            check("health fields", set(health), {"status"})
        with self.request("catalog", "GET", "/products") as products:
            check("products", set(products), set(IMPACT))
        with self.request("unknown", "GET", "/products/missing", status=404):
            pass

        credentials = {"username": "test-reader", "password": secrets.token_urlsafe(24)}
        with self.request("provision", "POST", "/auth/users", status=201, json=credentials) as user:
            check("default role", user["role"], "reader")
        with self.request("sign in", "POST", "/auth/login", json=credentials) as session:
            auth = {"Authorization": "Bearer " + session["access_token"]}
        with self.request("identity", "GET", "/auth/me", headers=auth) as identity:
            check("identity", identity, user)
        with self.request("read only", "POST", "/refresh", status=403, headers=auth, json={}):
            pass
        with self.request("sign out", "POST", "/auth/logout", headers=auth):
            pass
        with self.request("revoked", "GET", "/auth/me", status=401, headers=auth):
            pass
        with self.request("remove", "DELETE", "/auth/users/test-reader"):
            pass

        invalid = [
            {"products": [REPORT, "unknown"]},
            {"product": [REPORT]},
            {"products": None},
            {"products": [1]},
            {"products": REPORT},
        ]
        for body in invalid:
            with self.request(f"reject {body}", "POST", "/refresh", status=422, json=body):
                pass
            with self.request("unchanged", "GET", "/release") as current:
                check("release after rejection", current, previous)

        for index, (label, targets) in enumerate(refreshes(seed)):
            expected = set().union(*(IMPACT[name] for name in targets))
            if index == 0:  # The initial catalog has legacy evidence for every product.
                expected = set(IMPACT)
            with self.request(f"{label} {targets}", "POST", "/refresh", json={"products": targets}) as new:
                if new["id"] == previous["id"]:
                    raise AssertionError("refresh reused the release ID")
                artifacts = new["artifacts"]
                check("products", set(artifacts), set(IMPACT))
                changed = {key for key in IMPACT if artifacts[key] != previous["artifacts"][key]}
                check("rebuilt products", sorted(changed), sorted(expected))
            with self.request("published", "GET", "/release") as current:
                check("active release", current, new)
            with self.request("read back", "GET", f"/products/{REPORT}") as report:
                check("release", report["release"], new["id"])
                check("artifact", report["artifact"], artifacts[REPORT])
                check("monthly rows at SF0.01", report["rows"], 83)
                check("sample size", len(report["sample"]), 3)
            previous = new

    def run(self, seed):
        """Run the simulation runner operation.

        Args:
            seed (Any): Seed for a repeatable simulation.

        Returns:
            int: Outcome of the simulation runner operation.

        Raises:
            None.
        """
        failed = 0
        try:
            self.journey(seed)
        except Exception as error:
            failed = 1
            print(f"FAIL {self.case}: {type(error).__name__}: {error}")
        missing = [
            f"{method} {route.path}"
            for route in self.client.app.routes
            if isinstance(route, APIRoute) and route.include_in_schema
            for method in sorted(route.methods)
            if not any(verb == method and route.path_regex.fullmatch(url) for verb, url in self.called)
        ]
        print(f"{self.passed} passed, {failed} failed, {len(missing)} uncovered operations")
        for operation in missing:
            print(f"UNCOVERED {operation}")
        return int(bool(failed or missing))


def main():
    """Run the simulation command using the supplied command-line options.

    Args:
        None.

    Returns:
        Any: Main result.

    Raises:
        None.
    """
    seed = os.environ.get("SIMULATION_SEED") or secrets.token_hex(4)
    print(f"Replay with SIMULATION_SEED={shlex.quote(seed)} make simulation", flush=True)
    with simulation_client() as client:
        return SimulationRunner(client).run(seed)


if __name__ == "__main__":
    raise SystemExit(main())
