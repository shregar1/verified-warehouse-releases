import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from demo import REPORT, SHARED
from products import PRODUCTS
from server import create_app
from warehouse import StaleRelease, Warehouse


def quiet(_message):
    pass


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.warehouse = Warehouse(Path(scratch.name) / "test.duckdb", 0.01)
        cls.client = TestClient(create_app(cls.warehouse))

    def test_serves_nothing_before_the_first_release_then_reads_and_refreshes(self):
        warehouse, client = self.warehouse, self.client
        self.assertEqual(client.get("/health").json()["release"], None)
        self.assertEqual(client.get("/release").status_code, 503)
        self.assertEqual(client.get(f"/products/{REPORT}").status_code, 503)

        first = client.post("/refresh", json={}).json()
        self.assertEqual(first["artifacts"].keys(), PRODUCTS.keys())
        self.assertEqual(client.get("/release").json(), first)
        self.assertEqual(client.get("/health").json()["release"], first["id"])
        self.assertEqual(client.get("/products").json().keys(), PRODUCTS.keys())

        reader = warehouse.reader()
        body = client.get(f"/products/{REPORT}").json()
        self.assertEqual(body["release"], first["id"])
        self.assertEqual(body["artifact"], first["artifacts"][REPORT])
        self.assertEqual(body["rows"], reader.count(REPORT))
        month, booked_net, shipped, on_time = reader.sample(REPORT)[0]
        self.assertEqual(body["sample"][0], [month.isoformat(), str(booked_net), shipped, on_time])

        second = client.post("/refresh", json={"products": [SHARED]}).json()
        self.assertNotEqual(second["id"], first["id"])
        self.assertTrue(all(second["artifacts"][name] != first["artifacts"][name] for name in PRODUCTS))
        self.assertEqual(client.get(f"/products/{REPORT}").json()["release"], second["id"])

        with patch.object(warehouse, "publish", side_effect=StaleRelease("superseded")):
            self.assertEqual(client.post("/refresh", json={}).status_code, 409)
        self.assertEqual(warehouse.active().id, second["id"])

    def test_rejects_unknown_products(self):
        self.assertEqual(self.client.get("/products/nope").status_code, 404)
        self.assertEqual(self.client.post("/refresh", json={"products": ["nope"]}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
