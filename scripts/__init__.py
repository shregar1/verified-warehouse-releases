"""Expose the public interface of scripts.

Import shared names from scripts and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for scripts.
    adversarial.py: Run Alpha's test suite, recovery stress test and seeded API simulations.
    check_docstrings.py: Validate package, file, class and callable documentation.
    check_imports.py: Check ordered import blocks in repository Python sources, including local imports.
    client.py: Local simulation client with the same reference contract as Swagger.
    demo.py: Run a deterministic publication race over genuine TPC-H products.
    design_note.py: Build design-note.pdf: uv run --with reportlab python -m scripts.design_note design-note.pdf
    export.py: Stream a published product from a closed warehouse.
    launch_agent.py: Install the Alpha launch agent after provisioning the private service directory.
    operate.py: Supervise one private, loopback-only warehouse under macOS launchd.
    simulation.py: Replay warehouse API journeys against an isolated, legacy SF0.01 release.
    stress.py: Concurrent warehouse requests with a deterministic failure before publication.
    swagger.py: Short-lived, paired Swagger UI for the local Alpha operator.
    watchdog.py: Independent check. Schedule every minute with a missed-heartbeat monitor.
    wrk_server.py: Serve one disposable loopback benchmark worker.

Example:
    >>> from scripts import IScript
    >>> IScript is not None
    True
"""

from scripts.abstraction import IScript

__all__ = ["IScript"]
