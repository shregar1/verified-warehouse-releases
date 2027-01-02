"""Test server behavior.

Run these cases with python -m unittest tests.controllers.api.v1.test_server.

Class:
    ServerTests: Exercise server behavior.

Method:
    None.

Var:
    HERE (Any): Project root used to launch child processes.

Example:
    None.
"""

import io
import main
import os
import re
import secrets
import signal
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from pathlib import Path
from subprocess import DEVNULL, PIPE, Popen
from tempfile import TemporaryDirectory
from threading import Event, Timer
from unittest.mock import ANY, patch
from urllib.request import Request, urlopen

from app import Application
from constants.warehouse.product import PRODUCTS
from exceptions.warehouse import ContractError, StaleRelease
from scripts.client import ReferenceClient as TestClient
from scripts.demo import REPORT, SHARED
from services.warehouse import Warehouse
from tests.controllers.api.v1.abstraction import IV1ControllerTest
from utilities.hmac import DeviceHMAC, KEY_ENV

HERE = Path(__file__).resolve().parents[4]


class ServerTests(IV1ControllerTest, unittest.TestCase):
    """Exercise server behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        test_serves_nothing_before_the_first_release_then_reads_and_refreshes() (None): Verify that serves nothing before the first release then reads and refreshes.
        test_rejects_unknown_products() (None): Verify that rejects unknown products.
        test_refreshes_keep_at_most_the_release_they_replace() (None): Verify that refreshes keep at most the release they replace.
        test_overlapping_refresh_is_rejected_before_it_builds() (None): Verify that overlapping refresh is rejected before it builds.
        test_token_guards_everything_but_health() (None): Verify that token guards everything but health.
        test_refuses_to_listen_without_a_token() (None): Verify that refuses to listen without a token.
        test_graceful_shutdown_checkpoints_without_closing_the_owner() (None): Verify that graceful shutdown checkpoints without closing the owner.
        test_process_publishes_serves_and_stops_on_sigterm() (None): Verify that process publishes serves and stops on sigterm.
        run_main(token, serve) (None): Run main() on the test's own warehouse, with serve(app) in place of a listening server.
        test_sigterm_ends_start_up_at_once_and_serving_in_order() (None): Verify that sigterm ends start up at once and serving in order.
        test_first_build_that_fails_ends_the_start() (None): Verify that first build that fails ends the start.
        test_main_requires_the_token_and_writes_nothing_when_a_release_exists() (None): Verify that main requires the token and writes nothing when a release exists.

    Example:
        None.
    """

    def setUp(self):
        """Prepare isolated fixtures for each test.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "test.duckdb"
        self.warehouse = Warehouse(self.path, 0.01)
        self.addCleanup(lambda: self.warehouse.close())
        self.client = TestClient(Application(self.warehouse, "reader", "operator"),
                                 headers={"Authorization": "Bearer operator"})

    def test_serves_nothing_before_the_first_release_then_reads_and_refreshes(self):
        """Verify that serves nothing before the first release then reads and refreshes.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        warehouse, client = self.warehouse, self.client
        self.assertEqual(client.get("/health").json()["data"], {"status": "ok"})
        self.assertEqual(client.get("/release").status_code, 503)
        self.assertEqual(client.get(f"/products/{REPORT}").status_code, 503)

        first = client.post("/refresh", json={}).json()["data"]
        self.assertEqual(first["artifacts"].keys(), PRODUCTS.keys())
        self.assertEqual(client.get("/release").json()["data"], first)
        self.assertEqual(client.get("/health").json()["data"], {"status": "ok"})
        with patch.object(warehouse, "connection", side_effect=ContractError("private failure")):
            outage = client.get("/health")
            self.assertEqual(outage.status_code, 500)
            self.assertEqual(outage.json()["responseKey"], "CONTRACT_ERROR")
            self.assertNotIn("private failure", outage.text)
            self.assertNotIn("retry-after", outage.headers)
        listed = client.get("/products").json()["data"]
        self.assertEqual(listed.keys(), PRODUCTS.keys())
        self.assertEqual(listed[REPORT], {"owner": "Reporting", "grain": ["month"],
                                          "dependencies": ["daily_region_sales", "daily_shipmode_performance"]})

        reader = warehouse.reader()
        with patch.object(warehouse, "reader", wraps=warehouse.reader) as read:
            body = client.get(f"/products/{REPORT}").json()["data"]
        read.assert_called_once()  # so count and sample come from one release
        self.assertEqual(body["release"], first["id"])
        self.assertEqual(body["artifact"], first["artifacts"][REPORT])
        self.assertEqual(body["rows"], reader.count(REPORT))
        month, booked_net, shipped, on_time = reader.sample(REPORT)[0]
        self.assertEqual(body["sample"][0], [month.isoformat(), str(booked_net), shipped, on_time])

        with patch.dict(PRODUCTS, {"declared_later": PRODUCTS[REPORT]}):
            self.assertEqual(client.get("/products/declared_later").status_code, 404)

        second = client.post("/refresh", json={"products": [SHARED]}).json()["data"]
        self.assertNotEqual(second["id"], first["id"])
        self.assertTrue(all(second["artifacts"][name] != first["artifacts"][name] for name in PRODUCTS))
        self.assertEqual(client.get(f"/products/{REPORT}").json()["data"]["release"], second["id"])

        with patch.object(warehouse, "publish", side_effect=StaleRelease("superseded")):
            self.assertEqual(client.post("/refresh", json={}).status_code, 409)
        self.assertEqual(warehouse.active().id, second["id"])
        with patch.object(warehouse, "prune", side_effect=ContractError):
            self.assertEqual(client.post("/refresh", json={}).status_code, 500)
        # A failed refresh does not block the next, and an empty one rebuilds nothing.
        self.assertEqual(client.post("/refresh", json={}).json()["data"]["artifacts"], second["artifacts"])

    def test_rejects_unknown_products(self):
        """Verify that rejects unknown products.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.assertEqual(self.client.get("/products/nope").status_code, 404)
        self.assertEqual(self.client.post("/refresh", json={"products": ["nope"]}).status_code, 422)
        self.assertEqual(self.client.post("/refresh", json={"product": [SHARED]}).status_code, 422)
        self.assertIsNone(self.warehouse.active().id)

    def test_refreshes_keep_at_most_the_release_they_replace(self):
        """Verify that refreshes keep at most the release they replace.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for _ in range(4):
            self.assertEqual(self.client.post("/refresh", json={"products": [SHARED]}).status_code, 200)
        with self.warehouse.connection() as connection:
            versions = connection.execute(
                "SELECT count(*) FROM duckdb_tables() WHERE table_name LIKE 'artifact\\_%' ESCAPE '\\'"
            ).fetchone()[0]
        self.assertEqual(versions, 2 * len(PRODUCTS))

    def test_overlapping_refresh_is_rejected_before_it_builds(self):
        """Keep concurrent product reads pinned across publication and reject competing writers.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        building, finish, build = Event(), Event(), self.warehouse.build
        served = self.client.post("/refresh", json={}).json()["data"]
        pinned, resume, reader = Event(), Event(), self.warehouse.reader

        def slow_build(*args, **kwargs):
            """Return slow build.

            Args:
                args (tuple): Additional positional arguments.
                kwargs (dict): Additional keyword arguments.

            Returns:
                Any: Candidate returned to the caller.

            Raises:
                None.
            """
            candidate = build(*args, **kwargs)
            building.set()  # only now: a prune by the overlapping request would drop what this build made
            self.assertTrue(finish.wait(timeout=30))
            return candidate

        def hold_reader():
            """Pause after pinning a snapshot but before reading its count and sample.

            Args:
                None.

            Returns:
                Reader: Original pinned reader.

            Raises:
                AssertionError: The competing publication stalled.
            """
            result = reader()
            pinned.set()
            self.assertTrue(resume.wait(30))
            return result

        path = f"/products/{REPORT}"
        with (
            self.client,
            patch.object(self.warehouse, "build", side_effect=slow_build) as builds,
            ThreadPoolExecutor(max_workers=10) as pool,
        ):
            first = pool.submit(self.client.post, "/refresh", json={"products": [SHARED]})
            try:
                self.assertTrue(building.wait(30))
                readers = [pool.submit(self.client.get, path) for _ in range(8)]
                second = self.client.post("/refresh", json={})
                self.assertEqual((second.status_code, second.json()["responseKey"]), (409, "REFRESH_BUSY"))
                self.assertEqual(second.json()["responseMessage"], "Another refresh is running")
                responses = [future.result(timeout=15) for future in readers]
                self.assertTrue(all(item.status_code == 200 for item in responses))
                before = responses[0].json()["data"]
                self.assertTrue(all(item.json()["data"] == before for item in responses))
                self.assertEqual((before["release"], before["artifact"]), (served["id"], served["artifacts"][REPORT]))
                with patch.object(self.warehouse, "reader", side_effect=hold_reader):
                    delayed = pool.submit(self.client.get, path)
                    self.assertTrue(pinned.wait(15))
                finish.set()
                winner = first.result(timeout=30)
                self.assertEqual((winner.status_code, builds.call_count), (200, 1))
                published = winner.json()["data"]
                self.assertNotEqual(served["artifacts"][REPORT], published["artifacts"][REPORT])
                after = self.client.get(path).json()["data"]
                self.assertEqual(after, {**before, "release": published["id"], "artifact": published["artifacts"][REPORT]})
            finally:
                finish.set()
                resume.set()
            self.assertEqual(delayed.result(timeout=15).json()["data"], before)
            self.assertEqual(self.client.get(path).json()["data"], after)
            self.assertEqual(self.client.post("/refresh", json={}).status_code, 200)

    def test_token_guards_everything_but_health(self):
        """Verify that token guards everything but health.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        app = Application(self.warehouse, token="s3cr\u00e9t", operator_token="operator")
        client = TestClient(app, client=("127.0.0.1", 50000))  # as from a proxy on this machine
        health = client.get("/health")
        self.assertEqual(health.json()["data"], {"status": "ok"})
        guarded = [("GET", "/release"), ("GET", "/products"), ("GET", f"/products/{REPORT}"), ("POST", "/refresh"),
                   ("GET", "/docs"), ("GET", "/openapi.json"), ("GET", "/health/"), ("GET", "/no-such-page")]

        def unread():
            """Return unread.

            Args:
                None.

            Returns:
                Iterator: Values yielded during unread.

            Raises:
                AssertionError: The body of a refused request was read.
            """
            raise AssertionError("the body of a refused request was read")
            yield

        for value in (None, "Bearer wrong", "Bearer wr\u00f6ng", "Bearer s3cr\u00e9tx", "Bearer S3cr\u00e9t"):
            headers = {"Content-Type": "application/json"} | ({"Authorization": value.encode()} if value else {})
            for method, path in guarded:
                response = client.request(method, path, headers=headers, content=unread())
                self.assertEqual((response.status_code, response.headers["connection"]), (401, "close"), (path, value))
                self.assertEqual(response.headers["www-authenticate"], "Bearer")
        self.assertIsNone(self.warehouse.active().id)
        allowed = {"Authorization": "Bearer s3cr\u00e9t".encode()}
        self.assertEqual(client.post("/refresh", headers=allowed, json={}).status_code, 403)
        self.assertEqual(self.client.post("/refresh", json={}).status_code, 200)
        self.assertEqual(client.get("/release", headers=allowed).status_code, 200)
        odd = TestClient(Application(self.warehouse, token="\udce9"))  # how os.environ holds a byte that is not UTF-8
        self.assertEqual(odd.get("/health").status_code, 200)

    def test_refuses_to_listen_without_a_token(self):
        """Verify that refuses to listen without a token.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for host, environment in (("127.0.0.1", {}), ("0.0.0.0", {}), ("192.0.2.1", {"WAREHOUSE_TOKEN": " \n"}), ("", {})):
            errors = io.StringIO()
            with (
                self.subTest(host=host),
                patch.object(sys, "argv", ["main.py", "--host", host]),
                patch.dict(os.environ, environment, clear=True),
                patch.object(main, "Warehouse") as opened,
                patch.object(main.uvicorn, "run"),  # a regression must fail here, not start listening
                redirect_stderr(errors),
                self.assertRaises(SystemExit),
            ):
                main.main()
            opened.assert_not_called()
            self.assertIn("WAREHOUSE_TOKEN", errors.getvalue())

    def test_graceful_shutdown_checkpoints_without_closing_the_owner(self):
        """Verify that graceful shutdown checkpoints without closing the owner.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.client as client:
            release = client.post("/refresh", json={}).json()["data"]
        self.assertFalse(Path(f"{self.path}.wal").exists())
        self.assertEqual(self.warehouse.active().id, release["id"])

    def test_process_publishes_serves_and_stops_on_sigterm(self):
        """Verify that process publishes serves and stops on sigterm.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.warehouse.build(self.warehouse.active(), ())  # an earlier start that died before publishing
        self.warehouse.close()
        command = [sys.executable, "main.py", "--db", str(self.path), "--scale", "0.01", "--port", "0"]
        # no_proxy: urlopen would send its request to a proxy that this machine has configured.
        self.enterContext(patch.dict(os.environ, {KEY_ENV: secrets.token_hex(32), "WAREHOUSE_TOKEN": "read-test", "WAREHOUSE_OPERATOR_TOKEN": "", "WEB_CONCURRENCY": "4", "no_proxy": "*"}))
        log = ""
        with Popen(command, cwd=HERE, stdout=DEVNULL, stderr=PIPE, text=True) as process:
            watchdog = Timer(120, process.kill)
            self.addCleanup(watchdog.cancel)
            watchdog.start()
            for line in process.stderr:
                log += line
                if "Uvicorn running on" in line:
                    url = re.search(r"http://[\d.:]+", line)[0] + "/release"
                    with urlopen(Request(url, headers={"Authorization": "Bearer read-test", "X-Reference-ID": "process-test", "X-Device-Fingerprint": DeviceHMAC.from_env().issue()}), timeout=60) as response:
                        self.assertEqual(response.status, 200)
                    process.terminate()
        self.assertEqual(process.returncode, 0, log)
        self.assertRegex(log, rf"(?s)PRUNED {len(PRODUCTS)} .*START.*PUBLISHED")  # in this order
        self.assertFalse(Path(f"{self.path}.wal").exists())  # closed, not only killed

    def run_main(self, token, serve):
        """Run main() on the test's own warehouse, with serve(app) in place of a listening server.

        Args:
            token (Any): Token associated with the operation.
            serve (Any): Serve.

        Returns:
            None.

        Raises:
            None.
        """
        for stop in (signal.SIGINT, signal.SIGTERM):
            self.addCleanup(signal.signal, stop, signal.getsignal(stop))
        folder = self.path.with_name("new")
        with (
            patch.object(sys, "argv", ["main.py", "--db", f"{folder}/x", "--host", "localhost", "--port", "8001"]),
            patch.dict(os.environ, {"WAREHOUSE_TOKEN": token, "WAREHOUSE_OPERATOR_TOKEN": ""}),
            patch.object(main, "Warehouse", return_value=self.warehouse),
            patch("main.configure_logging"),
            patch.object(main.uvicorn, "run", side_effect=serve) as served,
        ):
            main.main()
        served.assert_called_once_with(
            ANY, host="localhost", port=8001, workers=1, http=main.BoundedHTTPProtocol,
            limit_concurrency=512, access_log=False, proxy_headers=False,
        )
        self.assertTrue(folder.exists())  # a fresh checkout has no .demo either
        self.warehouse.active()  # left open: closing it under a refresh that a second Ctrl-C outran would hang

    def test_sigterm_ends_start_up_at_once_and_serving_in_order(self):
        # An interrupt instead of the default action would wait for the first build.
        """Verify that sigterm ends start up at once and serving in order.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        def current():
            """Return current.

            Args:
                None.

            Returns:
                tuple: Current result.

            Raises:
                None.
            """
            return signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)

        before, handlers = current(), []

        def record(*_args, **_options):
            """Record test server.

            Args:
                _args (tuple): Args.
                _options (dict): Options.

            Returns:
                None.

            Raises:
                None.
            """
            handlers.append(current())

        with patch.object(self.warehouse, "publish", side_effect=record):
            self.run_main("token", record)
        self.assertEqual(handlers, [before, (signal.SIG_IGN, signal.SIG_IGN)])

    def test_first_build_that_fails_ends_the_start(self):
        """Verify that first build that fails ends the start.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with patch.object(self.warehouse, "build", side_effect=ContractError), self.assertRaises(ContractError):
            self.run_main("token", None)

    def test_main_requires_the_token_and_writes_nothing_when_a_release_exists(self):
        """Verify that main requires the token and writes nothing when a release exists.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.client.post("/refresh", json={})
        self.warehouse.build(self.warehouse.active(), (SHARED,))  # a refresh that died before publishing
        self.warehouse.close()
        written = self.path.stat().st_mtime_ns
        self.warehouse = Warehouse(self.path, 0.01)

        def serve(app, **_options):
            """Serve test server.

            Args:
                app (Any): Application that owns the request lifecycle.
                _options (dict): Options.

            Returns:
                None.

            Raises:
                None.
            """
            client = TestClient(app)
            self.assertEqual(client.get("/release").status_code, 401)
            self.assertEqual(client.get("/release", headers={"Authorization": "Bearer token"}).status_code, 200)

        with patch.dict(PRODUCTS, {"declared_later": PRODUCTS[REPORT]}):  # as after a deploy that adds a product
            self.run_main(" token\n", serve)
        # A start has to work where nothing can be written, so what that refresh left waits for the next one's prune.
        self.assertFalse(Path(f"{self.path}.wal").exists())
        self.assertEqual(self.path.stat().st_mtime_ns, written)


if __name__ == "__main__":
    unittest.main()
