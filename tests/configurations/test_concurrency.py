"""Test request and connection limits.

Run these cases with python -m unittest tests.configurations.test_concurrency.

Class:
    ConcurrencyTests: Exercise startup settings and HTTP connection admission.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import asyncio
import os
import sys
import unittest
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import Mock, patch

from starlette.responses import PlainTextResponse
from uvicorn import Config
from uvicorn.server import ServerState

from configurations.runtime import settings
from configurations.transport import BoundedHTTPProtocol
from tests.configurations.abstraction import IConfigurationTest


class ConcurrencyTests(IConfigurationTest, unittest.IsolatedAsyncioTestCase):
    """Exercise startup settings and HTTP connection admission.

    Attributes:
        None.

    Methods:
        test_limits_and_precedence() (None): Read defaults, environment and explicit flags.
        test_invalid_limits() (None): Reject malformed or inconsistent budgets at startup.
        test_full_listener() (None): Keep admitted clients running and reuse released slots.
        test_retry_backpressure() (None): Respond before pausing a single keep-alive connection.
        test_retry_disconnect() (None): Cancel the retry timer when its client disconnects.
        test_incomplete_headers() (None): Expire stalled headers without interrupting a request.
        test_incomplete_followup_headers() (None): Bound follow-up headers after a complete response.

    Example:
        None.
    """

    def _limits(self, flags=(), **env):
        """Parse only the requested command line and environment.

        Args:
            flags (tuple): Command-line arguments after the program name.
            env (str): Configuration values for this test.

        Returns:
            tuple: Maximum in-flight requests and open connections.

        Raises:
            SystemExit: Argument parsing rejected the limits.
        """
        with (
            patch.dict(os.environ, {"WAREHOUSE_TOKEN": "reader", **env}, clear=True),
            patch.object(sys, "argv", ["main.py", *flags]),
        ):
            args, _, _ = settings()
        return args.max_in_flight, args.max_connections

    def test_limits_and_precedence(self):
        """Read defaults, environment and explicit flags.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.assertEqual(self._limits(), (64, 512))
        env = {"WAREHOUSE_MAX_IN_FLIGHT": "8", "WAREHOUSE_MAX_CONNECTIONS": "32"}
        self.assertEqual(self._limits(**env), (8, 32))
        self.assertEqual(self._limits(("--max-in-flight", "12"), **env), (12, 32))
        self.assertEqual(self._limits(("--max-connections", "8"), **env), (8, 8))
        self.assertEqual(self._limits(("--max-in-flight", "1", "--max-connections", "1")), (1, 1))

    def test_invalid_limits(self):
        """Reject malformed or inconsistent budgets at startup.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for flags, env in (
            (("--max-in-flight", "0"), {}),
            (("--max-in-flight", "-1"), {}),
            (("--max-connections", "0"), {}),
            (("--max-connections", "many"), {}),
            (("--max-connections", "7"), {"WAREHOUSE_MAX_IN_FLIGHT": "8"}),
            ((), {"WAREHOUSE_MAX_IN_FLIGHT": "2.5"}),
            ((), {"WAREHOUSE_MAX_CONNECTIONS": "-5"}),
        ):
            with self.subTest(flags=flags, env=env), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    self._limits(flags, **env)
                self.assertEqual(caught.exception.code, 2)

    def _connect(self, state, app=None):
        """Give Uvicorn a local transport with observable writes and close calls.

        Args:
            state (ServerState): Connection and task registries shared by this worker.
            app (Callable | None): Optional application that requests a read pause.

        Returns:
            BoundedHTTPProtocol: The protocol for the newly opened client.

        Raises:
            None.
        """
        config = Config(
            app or PlainTextResponse("ok"), interface="asgi3", limit_concurrency=2,
            log_config=None, proxy_headers=False,
        )
        protocol = BoundedHTTPProtocol(config, state, {})
        transport = Mock(spec=asyncio.Transport)
        transport.get_extra_info.return_value = None
        transport.is_closing.return_value = False
        protocol.connection_made(transport)
        self.addCleanup(lambda: protocol in state.connections and protocol.connection_lost(None))
        return protocol

    async def _retry(self, scope, receive, send):
        """Simulate an early rejection followed by a successful read.

        Args:
            scope (dict): The current HTTP exchange.
            receive (Callable): Request body receiver.
            send (Callable): Response writer.

        Returns:
            None.

        Raises:
            None.
        """
        busy = scope["path"] == "/busy"
        scope["state"]["pause_retries"] = busy
        await PlainTextResponse("retry" if busy else "ok", 503 if busy else 200)(scope, receive, send)

    async def test_retry_backpressure(self):
        """Respond before pausing a single keep-alive connection.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        state = ServerState()
        retry = self._connect(state, self._retry)
        other = self._connect(state, self._retry)
        request = b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"
        retry.data_received(b"GET /busy HTTP/1.1\r\nHost: localhost\r\n\r\n" + request)
        other.data_received(request)
        await asyncio.gather(*state.tasks)
        self.assertIn(b"503 Service Unavailable", retry.transport.write.call_args_list[0].args[0])
        self.assertIn(b"200 OK", other.transport.write.call_args_list[0].args[0])
        self.assertTrue(retry.flow.read_paused)
        self.assertEqual(state.total_requests, 1)
        retry.transport.close.assert_not_called()
        retry.retry_timer.cancel()
        retry._resume_requests()
        await asyncio.gather(*state.tasks)
        self.assertEqual(state.total_requests, 3)
        self.assertFalse(retry.flow.read_paused)
        self.assertIsNone(retry.retry_timer)
        self.assertTrue(any(b"200 OK" in call.args[0] for call in retry.transport.write.call_args_list))

    async def test_retry_disconnect(self):
        """Cancel the retry timer when its client disconnects.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        state = ServerState()
        client = self._connect(state, self._retry)
        client.data_received(b"GET /busy HTTP/1.1\r\nHost: localhost\r\n\r\n")
        await asyncio.gather(*state.tasks)
        client.connection_lost(None)
        self.assertTrue(client.retry_timer.cancelled())
        self.assertEqual(state.total_requests, 1)
        self.assertFalse(state.connections)

    async def test_full_listener(self):
        """Keep admitted clients running and reuse released slots.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        state = ServerState()
        first = self._connect(state)
        second = self._connect(state)
        extra = self._connect(state)
        extra.transport.close.assert_called_once()
        extra.connection_lost(None)
        self.assertEqual(state.connections, {first, second})

        # At the exact ceiling, the original Uvicorn check rejected both clients.
        for protocol in (first, second):
            protocol.data_received(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        await asyncio.gather(*state.tasks)
        for protocol in (first, second):
            protocol.transport.close.assert_not_called()
            self.assertIn(b"200 OK", protocol.transport.write.call_args_list[0].args[0])

        first.connection_lost(None)
        replacement = self._connect(state)
        replacement.transport.close.assert_not_called()
        self.assertEqual(state.connections, {second, replacement})

    async def test_incomplete_followup_headers(self):
        """Bound follow-up headers after a complete response.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        state = ServerState()
        client = self._connect(state)
        initial = client.header_deadline
        client.data_received(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        await asyncio.gather(*state.tasks)
        self.assertTrue(initial.cancelled())
        client.data_received(b"GET / HTTP/1.1\r\nHost: local")
        followup = client.header_deadline
        self.assertIsNotNone(followup)
        client.data_received(b"ho")
        self.assertIs(client.header_deadline, followup)
        client.data_received(b"st\r\n\r\n")
        await asyncio.gather(*state.tasks)
        self.assertTrue(followup.cancelled())
        client.transport.close.assert_not_called()
        client.data_received(b"GET /")
        client._expire_headers()
        client.transport.close.assert_called_once()

    async def test_incomplete_headers(self):
        """Expire stalled headers without interrupting a request.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        state = ServerState()
        loop = asyncio.get_running_loop()
        with patch.object(loop, "call_later", wraps=loop.call_later) as schedule:
            idle = self._connect(state)
        delay, expire = schedule.call_args.args
        self.assertEqual(delay, 10)
        expire()
        idle.transport.close.assert_called_once()
        idle.connection_lost(None)
        self.assertTrue(idle.header_deadline.cancelled())

        partial = self._connect(state)
        active = self._connect(state)
        partial.data_received(b"GET / HTTP/1.1\r\nHost: local")
        active.data_received(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        # Simulate the deadline before the scheduled ASGI task can send a response.
        partial._expire_headers()
        active._expire_headers()
        partial.transport.close.assert_called_once()
        partial.connection_lost(None)
        await asyncio.gather(*state.tasks)
        active.transport.close.assert_not_called()
        self.assertIn(b"200 OK", active.transport.write.call_args_list[0].args[0])
        self.assertEqual(state.connections, {active})
