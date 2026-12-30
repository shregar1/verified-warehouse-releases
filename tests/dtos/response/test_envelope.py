from unittest import TestCase

from controllers.responses import success
from dtos.response.payloads import Health
from tests.dtos.response.abstraction import IResponseDTOTest


class EnvelopeTests(IResponseDTOTest, TestCase):
    def test_wire_aliases_and_typed_data(self):
        envelope = success("health", {"status": "ok"}, "urn", "ref")
        self.assertIsInstance(envelope.data, Health)
        body = envelope.model_dump(by_alias=True)
        self.assertEqual(body["transactionUrn"], "urn")
        self.assertEqual(body["referenceUrn"], "ref")
        self.assertEqual(body["responseKey"], "HEALTH_SUCCESS")
