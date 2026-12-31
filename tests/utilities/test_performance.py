"""Exercise admission, task cancellation, streaming and process metrics.

Run python -m unittest tests.utilities.test_performance.

Class:
    RuntimeTests: Verify bounded request handling and measurement.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from tests.utilities.abstraction import IUtilityTest
from utilities.performance import RequestBudget, measure, monitor_loop, record_compression, snapshot


class RuntimeTests(IUtilityTest, IsolatedAsyncioTestCase):
    """Test deadline and saturation boundaries with real event-loop cancellation.

    Attributes:
        None.

    Methods:
        test_admission() (None): Bound, reduce and recover admission.
        test_timeout() (None): Respect deadlines, caller cancellation and application errors.
        test_stream() (None): Leave mutations and started responses alone.
        test_metrics() (None): Measure named operations and clean up sampling tasks.

    Example:
        None.
    """

    def test_admission(self):
        """Validate a fixed ceiling and opt-in adaptation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for args in ((True,), (1, -1), (1, 30, -1), (1, 0, 60001)):
            with self.assertRaises(ValueError):
                RequestBudget(*args)
        gate = RequestBudget(2, target_ms=50)
        self.assertTrue(gate.acquire())
        self.assertTrue(gate.acquire())
        self.assertFalse(gate.acquire())
        for _ in range(32):
            gate._observe(0.1)
        self.assertEqual(gate.limit, 1)
        gate.release()
        self.assertFalse(gate.acquire())
        gate.release()
        for _ in range(64):
            gate._observe(0.001)
        self.assertEqual(gate.limit, 2)
        with self.assertRaises(ValueError):
            gate.release()

    async def test_timeout(self):
        """Distinguish deadline expiry from child errors and parent cancellation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        gate = RequestBudget(1)
        gate.deadline = 0.01
        timed_out = AsyncMock()
        hold = asyncio.Event()
        started = asyncio.Event()

        async def wait(scope, receive, send):
            """Wait until cancelled by the owning operation.

            Args:
                scope (dict): Request metadata.
                receive (Callable): ASGI receiver.
                send (Callable): ASGI sender.

            Returns:
                None.

            Raises:
                None.
            """
            started.set()
            await hold.wait()

        args = ({"method": "GET"}, AsyncMock(), AsyncMock(), timed_out)
        await gate.dispatch(wait, *args)
        timed_out.assert_awaited_once()
        with self.assertRaisesRegex(TimeoutError, "upstream"):
            await gate.dispatch(AsyncMock(side_effect=TimeoutError("upstream")), *args)
        started.clear()
        task = asyncio.create_task(gate.dispatch(wait, *args))
        await started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        timed_out.assert_awaited_once()

    async def test_stream(self):
        """Preserve the response after headers and allow writes to finish.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        gate = RequestBudget(1)
        gate.deadline = 0.01
        timeout = AsyncMock()
        sender = AsyncMock()

        async def serve(scope, receive, send):
            """Simulate response time longer than the read timeout.

            Args:
                scope (dict): Request metadata.
                receive (Callable): ASGI receiver.
                send (Callable): ASGI sender.

            Returns:
                None.

            Raises:
                None.
            """
            if scope["method"] == "POST":
                await asyncio.sleep(0.025)
            await send({"type": "http.response.start", "status": 200})
            await asyncio.sleep(0.025)
            await send({"type": "http.response.body", "body": b"done"})

        for method in ("GET", "POST"):
            await gate.dispatch(serve, {"method": method}, AsyncMock(), sender, timeout)
        self.assertEqual(sender.await_count, 4)
        timeout.assert_not_awaited()

    async def test_metrics(self):
        """Reject unbounded metric names and remove the sampler on shutdown.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        tasks = asyncio.all_tasks()
        with self.assertRaises(ValueError), measure("private query text"):
            self.fail()
        async with monitor_loop():
            with measure("db_query"):
                record_compression("gzip", 2000, 500, 0.001)
            await asyncio.sleep(0)
            self.assertTrue(any(t.get_name() == "event-loop-lag" for t in asyncio.all_tasks() - tasks))
        self.assertFalse(asyncio.all_tasks() - tasks)
        self.assertGreater(snapshot()["process_cpu_seconds_total"], 0)
