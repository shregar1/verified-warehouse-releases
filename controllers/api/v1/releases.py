from fastapi import Response

from abstractions.controller import ControllerLayer
from decorators.access import Role, access
from dtos.orchestrator.releases import ProductInput, RefreshInput
from dtos.request.refresh import Refresh


@access(Role.PUBLIC)
class HealthController(ControllerLayer):
    path = "/health"
    name = "health"

    def handle(self):
        return self.orchestrator.execute()


@access(Role.READER)
class ReleaseFetchController(ControllerLayer):
    path = "/release"
    name = "release"

    def handle(self):
        return self.orchestrator.execute()


@access(Role.READER)
class ProductsController(ControllerLayer):
    path = "/products"
    name = "products"

    def handle(self):
        return self.orchestrator.execute()


@access(Role.READER)
class ProductController(ControllerLayer):
    path = "/products/{name}"
    name = "product"

    def handle(self, name: str):
        return self.orchestrator.execute(ProductInput(name=name))


@access(Role.OPERATOR)
class RefreshController(ControllerLayer):
    path = "/refresh"
    name = "refresh"
    methods = ("POST",)

    def handle(self, body: Refresh, response: Response):
        result = self.orchestrator.execute(RefreshInput(products=tuple(body.products)))
        if self.idempotency_key:
            response.headers["Idempotency-Replayed"] = str(result.replayed).lower()
        return result.release
