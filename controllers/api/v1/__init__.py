"""Expose the public interface of controllers.api.v1.

Import shared names from controllers.api.v1 and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for controllers.api.v1.
    accounts.py: Define accounts controllers types.
    releases.py: Define releases controllers types.

Example:
    >>> from controllers.api.v1 import CONTROLLERS
    >>> CONTROLLERS is not None
    True
"""

from controllers.api.v1.abstraction import IV1Controller
from controllers.api.v1.accounts import (
    CreateController,
    IdentityController,
    LoginController,
    LogoutController,
    RemoveController,
)
from controllers.api.v1.releases import (
    HealthController,
    ProductController,
    ProductsController,
    RefreshController,
    ReleaseFetchController,
)

CONTROLLERS = (
    CreateController,
    RemoveController,
    LoginController,
    LogoutController,
    IdentityController,
    HealthController,
    ReleaseFetchController,
    ProductsController,
    ProductController,
    RefreshController,
)

__all__ = ["CONTROLLERS", "IV1Controller"]
