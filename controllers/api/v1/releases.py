from fastapi import Response

from constants.api.definition import APIDefinition
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from decorators.timer import timer
from dtos.orchestrator.releases import ProductInput, RefreshInput
from dtos.request.refresh import Refresh


class HealthController(IV1Controller):
    @api(APIDefinition.HEALTH)
    @timer("controller")
    def handle(self):
        return self.orchestrator.execute()


class ReleaseFetchController(IV1Controller):
    @api(APIDefinition.RELEASE)
    @timer("controller")
    def handle(self):
        return self.orchestrator.execute()


class ProductsController(IV1Controller):
    @api(APIDefinition.PRODUCTS)
    @timer("controller")
    def handle(self):
        return self.orchestrator.execute()


class ProductController(IV1Controller):
    @api(APIDefinition.PRODUCT)
    @timer("controller")
    def handle(self, name: str):
        return self.orchestrator.execute(ProductInput(name=name))


class RefreshController(IV1Controller):
    @api(APIDefinition.REFRESH)
    @timer("controller")
    def handle(self, body: Refresh, response: Response):
        result = self.orchestrator.execute(RefreshInput(products=tuple(body.products)))
        if self.request_idempotency_key:
            response.headers["Idempotency-Replayed"] = str(result.replayed).lower()
        return result.release
