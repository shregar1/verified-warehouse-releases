"""Compatibility entry point for existing deployments."""

from application import create_app
from dtos.request.refresh import Refresh
from main import main

__all__ = ["create_app", "Refresh", "main"]

if __name__ == "__main__":
    main()
