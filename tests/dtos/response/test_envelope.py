"""Test envelope behavior.

Run these cases with python -m unittest tests.dtos.response.test_envelope.

Class:
    EnvelopeTests: Exercise envelope behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from controllers.responses import success
from dtos.response.payloads import Health
from tests.dtos.response.abstraction import IResponseDTOTest


class EnvelopeTests(IResponseDTOTest, TestCase):
    """Exercise envelope behavior.

    Attributes:
        None.

    Methods:
        test_wire_aliases_and_typed_data() (None): Verify that wire aliases and typed data.

    Example:
        None.
    """

    def test_wire_aliases_and_typed_data(self):
        """Verify that wire aliases and typed data.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        envelope = success("health", {"status": "ok"}, "urn", "ref")
        self.assertIsInstance(envelope.data, Health)
        body = envelope.model_dump(by_alias=True)
        self.assertEqual(body["transactionUrn"], "urn")
        self.assertEqual(body["referenceUrn"], "ref")
        self.assertEqual(body["responseKey"], "HEALTH_SUCCESS")
