"""Serve a disposable loopback application for a single native wrk step.

Run through python -m utilities.wrk. The parent reserves a loopback socket and
supplies a clean environment, short-lived credentials and a private directory.

Class:
    None.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import logging
import os
import resource
import socket
import sys
import time
import uvicorn
from contextlib import asynccontextmanager, redirect_stderr
from pathlib import Path

from starlette.responses import Response

from app import Application
from configurations.transport import BoundedHTTPProtocol
from services.warehouse import Warehouse
from startup import bootstrap, configure_logging
from utilities.wrk_metrics import PAYLOAD, benchmark_body


def _serve(listener, directory, sockets, policy):
    """Run a temporary application with no dependency on a developer's live service.

    Args:
        listener (socket.socket): Socket already bound by the parent process.
        directory (Path): Scratch directory owned by the launcher.
        sockets (int): Bound on simultaneous transport connections.
        policy (bool): Use the normal service budgets.

    Returns:
        None.

    Raises:
        ValueError: The launcher socket or benchmark limits are invalid.
    """
    if listener.getsockname()[0] != "127.0.0.1" or not 512 <= sockets <= 2112 or (policy and sockets != 512):
        raise ValueError("Expected a bounded loopback benchmark socket")
    # Keep normal authentication, verification, publication and read paths.
    # Only the disposable worker receives the larger reader budget.
    with open(os.devnull, "w") as sink, redirect_stderr(sink):
        configure_logging()
        if not policy:
            # Exclude verbose tracing from the capacity measurement only.
            logging.disable(logging.INFO)
        warehouse = Warehouse(directory / "warehouse.duckdb", 0.05)
        try:
            bootstrap(warehouse)
            app = Application(
                warehouse, os.environ["WAREHOUSE_TOKEN"], read_limit=None if policy else 1_000_000
            )
            _run(app, listener, sockets)
        finally:
            warehouse.close()


def _run(app, listener, sockets):
    """Serve the warehouse until the parent requests shutdown.

    Args:
        app (Application): Warehouse HTTP application.
        listener (socket.socket): Reserved local socket.
        sockets (int): Maximum simultaneous transport connections.

    Returns:
        None.

    Raises:
        None.
    """
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=listener.getsockname()[1],
        http=BoundedHTTPProtocol,
        limit_concurrency=sockets,
        access_log=False,
        proxy_headers=False,
        log_level="warning",
    )
    if os.environ.get("WRK_PAYLOAD") == "1":
        content = benchmark_body()

        @app.get(PAYLOAD, include_in_schema=False)
        async def payload():
            """Serve a fixed protected response in the disposable worker only.

            Args:
                None.

            Returns:
                Response: Identical plain bytes before middleware negotiates encoding.

            Raises:
                None.
            """
            return Response(content, media_type="application/json")

    # Uvicorn re-raises SIGTERM after graceful shutdown. Emit the counters
    # while ASGI is draining, before the signal reaches the process again.
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def measured_lifespan(application):
        """Measure server CPU time across the active lifetime of this worker.

        Args:
            application (Application): Disposable local service.

        Returns:
            Iterator: Original lifespan state.

        Raises:
            None.
        """
        async with original_lifespan(application) as state:
            started = time.process_time()
            try:
                yield state
            finally:
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                peak_mib = rss / (1024 * 1024 if sys.platform == "darwin" else 1024)
                print(
                    f"Worker serving_cpu_seconds={time.process_time() - started:.3f} "
                    f"process_peak_rss_mib={peak_mib:.2f}",
                    flush=True,
                )

    app.router.lifespan_context = measured_lifespan
    uvicorn.Server(config).run(sockets=[listener])


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as bound:
        _serve(bound, Path(os.environ["TMPDIR"]), int(sys.argv[2]), sys.argv[3] == "policy")
