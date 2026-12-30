"""Define releases orchestrator types.

Import HealthOrchestrator, ReleaseOrchestrator, ProductsOrchestrator from orchestrator.api.v1.releases.

Class:
    HealthOrchestrator: Coordinate the services needed for health.
    ReleaseOrchestrator: Coordinate the services needed for release.
    ProductsOrchestrator: Coordinate the services needed for products.
    ProductOrchestrator: Coordinate the services needed for product.
    RefreshOrchestrator: Handle replay, admission, staging and publication for a refresh.

Method:
    public_release(release, response_type) (Release): Return public release.

Var:
    None.

Example:
    >>> from orchestrator.api.v1.releases import HealthOrchestrator
    >>> callable(HealthOrchestrator.execute)
    True
"""

from dependencies.dto import DTODependency
from dtos.orchestrator.releases import ProductInput, RefreshInput, RefreshResult
from dtos.response.payloads import Definition, Health, Product, Release
from dtos.service.releases import ProductQuery, RefreshCommand
from orchestrator.api.v1.abstraction import IV1Orchestrator
from services.releases import ReleaseService


def public_release(release, response_type) -> Release:
    """Return public release.

    Args:
        release (Release): Published snapshot used for this operation.
        response_type (Any): Response type.

    Returns:
        Release: Public release result.

    Raises:
        None.
    """
    return response_type(id=release.id, artifacts=dict(release.artifacts))


class HealthOrchestrator(IV1Orchestrator[ReleaseService]):
    """Coordinate the services needed for health.

    Attributes:
        health_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute() (Health): Run the health operation.

    Example:
        >>> from orchestrator.api.v1.releases import HealthOrchestrator
        >>> callable(HealthOrchestrator.execute)
        True
    """
    health_dto = DTODependency(Health)

    @IV1Orchestrator.step(__name__, "orchestrator.health")
    def execute(self) -> Health:
        """Run the health operation.

        Args:
            None.

        Returns:
            Health: Outcome of the health orchestrator operation.

        Raises:
            None.
        """
        self.service.health()
        return self.health_dto(status="ok")


class ReleaseOrchestrator(IV1Orchestrator[ReleaseService]):
    """Coordinate the services needed for release.

    Attributes:
        release_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute() (Release): Run the release operation.

    Example:
        >>> from orchestrator.api.v1.releases import ReleaseOrchestrator
        >>> callable(ReleaseOrchestrator.execute)
        True
    """
    release_dto = DTODependency(Release)

    @IV1Orchestrator.step(__name__, "orchestrator.release")
    def execute(self) -> Release:
        """Run the release operation.

        Args:
            None.

        Returns:
            Release: Outcome of the release orchestrator operation.

        Raises:
            None.
        """
        return public_release(self.service.release(), self.release_dto)


class ProductsOrchestrator(IV1Orchestrator[ReleaseService]):
    """Coordinate the services needed for products.

    Attributes:
        definition_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute() (dict[str, Definition]): Run the products operation.

    Example:
        >>> from orchestrator.api.v1.releases import ProductsOrchestrator
        >>> callable(ProductsOrchestrator.execute)
        True
    """
    definition_dto = DTODependency(Definition)

    @IV1Orchestrator.step(__name__, "orchestrator.products")
    def execute(self) -> dict[str, Definition]:
        """Run the products operation.

        Args:
            None.

        Returns:
            dict[str, Definition]: Outcome of the products orchestrator operation.

        Raises:
            None.
        """
        return {
            name: self.definition_dto(
                owner=product.owner, dependencies=product.dependencies, grain=product.grain
            )
            for name, product in self.service.products().items()
        }


class ProductOrchestrator(IV1Orchestrator[ReleaseService]):
    """Coordinate the services needed for product.

    Attributes:
        product_dto (DTODependency): Injected DTO dependency.
        product_query_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(query) (Product): Run the product operation.

    Example:
        >>> from orchestrator.api.v1.releases import ProductOrchestrator
        >>> from inspect import signature
        >>> 'query' in signature(ProductOrchestrator.execute).parameters
        True
    """
    product_dto = DTODependency(Product)
    product_query_dto = DTODependency(ProductQuery)

    @IV1Orchestrator.step(__name__, "orchestrator.product")
    def execute(self, query: ProductInput) -> Product:
        # Keep one reader pinned across both queries.
        """Run the product operation.

        Args:
            query (ProductInput): Query.

        Returns:
            Product: Outcome of the product orchestrator operation.

        Raises:
            None.
        """
        name = query.name
        reader = self.service.product_reader(self.product_query_dto(name=name))
        return self.product_dto(
            product=name,
            release=reader.release.id,
            artifact=reader.release.artifacts[name],
            rows=reader.count(name),
            sample=self.service.sample(reader, name),
        )


class RefreshOrchestrator(IV1Orchestrator[ReleaseService]):
    """Handle replay, admission, staging and publication for a refresh.

    Attributes:
        refresh_command_dto (DTODependency): Injected DTO dependency.
        refresh_result_dto (DTODependency): Injected DTO dependency.
        release_dto (DTODependency): Injected DTO dependency.

    Methods:
        execute(body) (RefreshResult): Return a committed replay or build and publish the requested products.

    Example:
        >>> from orchestrator.api.v1.releases import RefreshOrchestrator
        >>> from inspect import signature
        >>> 'body' in signature(RefreshOrchestrator.execute).parameters
        True
    """
    refresh_command_dto = DTODependency(RefreshCommand)
    refresh_result_dto = DTODependency(RefreshResult)
    release_dto = DTODependency(Release)

    @IV1Orchestrator.step(__name__, "orchestrator.refresh")
    def execute(self, body: RefreshInput) -> RefreshResult:
        """Return a committed replay or build and publish the requested products.

        Args:
            body (RefreshInput): Payload supplied by the caller.

        Returns:
            RefreshResult: Outcome of the refresh orchestrator operation.

        Raises:
            None.
        """
        command = self.refresh_command_dto(products=body.products)
        with self.service.claim(command) as claim:
            if claim.previous is not None:
                return self.refresh_result_dto(
                    release=public_release(claim.previous, self.release_dto), replayed=True
                )
            with self.service.admit(command):
                candidate = self.service.build(command.products)
                release = self.service.publish(candidate, claim.key)
                return self.refresh_result_dto(
                    release=public_release(release, self.release_dto), replayed=False
                )
