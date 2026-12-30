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
