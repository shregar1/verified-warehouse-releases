"""Expose the public interface of dtos.orchestrator.

Import shared names from dtos.orchestrator and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for dtos.orchestrator.
    accounts.py: Validated controller inputs. Project only the actor data needed by each use case.
    releases.py: Define releases orchestrator dtos types.

Example:
    >>> from dtos.orchestrator import IOrchestratorDTO
    >>> IOrchestratorDTO is not None
    True
"""

from dtos.orchestrator.abstraction import IOrchestratorDTO

__all__ = ["IOrchestratorDTO"]
