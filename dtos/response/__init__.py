"""Expose the public interface of dtos.response.

Import shared names from dtos.response and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for dtos.response.
    envelope.py: Describe the fields carried by Envelope.
    payloads.py: Public response data schemas. Storage identity and verifier fields stay private.

Example:
    >>> from dtos.response import IResponseDTO
    >>> IResponseDTO is not None
    True
"""

from dtos.response.abstraction import IResponseDTO

__all__ = ["IResponseDTO"]
