"""Define releases controllers types.

Import HealthController, ReleaseFetchController, ProductsController from controllers.api.v1.releases. Register the controller with the API router during application setup.

Class:
    HealthController: Handle HTTP requests for health.
    ReleaseFetchController: Handle HTTP requests for release fetch.
    ProductsController: Handle HTTP requests for products.
    ProductController: Handle HTTP requests for product.
    RefreshController: Validate the requested products and return the resulting warehouse release.

Method:
    None.

Var:
    None.

Example:
    >>> from controllers.api.v1.releases import HealthController
    >>> callable(HealthController.handle)
    True
"""

from fastapi import Response

from constants.api.definition import APIDefinition
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from decorators.timer import timer
from dependencies.dto import DTODependency
from dtos.orchestrator.releases import ProductInput, RefreshInput
from dtos.request.refresh import Refresh


class HealthController(IV1Controller):
    """Handle HTTP requests for health.

    Attributes:
        None.

    Methods:
        handle() (Any): Handle the health request and return its response.

    Example:
        >>> from controllers.api.v1.releases import HealthController
        >>> callable(HealthController.handle)
        True
    """

    @api(APIDefinition.HEALTH)
    @timer("controller")
    def handle(self):
        """Handle the health request and return its response.

        Args:
            None.

        Returns:
            Any: Response for the health endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute()


class ReleaseFetchController(IV1Controller):
    """Handle HTTP requests for release fetch.

    Attributes:
        None.

    Methods:
        handle() (Any): Handle the release fetch request and return its response.

    Example:
        >>> from controllers.api.v1.releases import ReleaseFetchController
        >>> callable(ReleaseFetchController.handle)
        True
    """

    @api(APIDefinition.RELEASE)
    @timer("controller")
    def handle(self):
        """Handle the release fetch request and return its response.

        Args:
            None.

        Returns:
            Any: Response for the release fetch endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute()


class ProductsController(IV1Controller):
    """Handle HTTP requests for products.

    Attributes:
        None.

    Methods:
        handle() (Any): Handle the products request and return its response.

    Example:
        >>> from controllers.api.v1.releases import ProductsController
        >>> callable(ProductsController.handle)
        True
    """

    @api(APIDefinition.PRODUCTS)
    @timer("controller")
    def handle(self):
        """Handle the products request and return its response.

        Args:
            None.

        Returns:
            Any: Response for the products endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute()


class ProductController(IV1Controller):
    """Handle HTTP requests for product.

    Attributes:
        product_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(name) (Any): Handle the product request and return its response.

    Example:
        >>> from controllers.api.v1.releases import ProductController
        >>> from inspect import signature
        >>> 'name' in signature(ProductController.handle).parameters
        True
    """
    product_input_dto = DTODependency(ProductInput)

    @api(APIDefinition.PRODUCT)
    @timer("controller")
    def handle(self, name: str):
        """Handle the product request and return its response.

        Args:
            name (str): Name that identifies the requested item.

        Returns:
            Any: Response for the product endpoint.

        Raises:
            None.
        """
        return self.orchestrator.execute(self.product_input_dto(name=name))


class RefreshController(IV1Controller):
    """Validate the requested products and return the resulting warehouse release.

    Attributes:
        refresh_input_dto (DTODependency): Injected DTO dependency.

    Methods:
        handle(body, response) (Any): Handle the refresh request and return its response.

    Example:
        >>> from controllers.api.v1.releases import RefreshController
        >>> from inspect import signature
        >>> 'body' in signature(RefreshController.handle).parameters
        True
    """
    refresh_input_dto = DTODependency(RefreshInput)

    @api(APIDefinition.REFRESH)
    @timer("controller")
    def handle(self, body: Refresh, response: Response):
        """Handle the refresh request and return its response.

        Args:
            body (Refresh): Payload supplied by the caller.
            response (Response): Response sent to the caller.

        Returns:
            Any: Response for the refresh endpoint.

        Raises:
            None.
        """
        result = self.orchestrator.execute(self.refresh_input_dto(products=tuple(body.products)))
        if self.request_idempotency_key:
            response.headers["Idempotency-Replayed"] = str(result.replayed).lower()
        return result.release
