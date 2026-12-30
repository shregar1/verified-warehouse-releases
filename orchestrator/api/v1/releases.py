from dependencies.dto import DTODependency
from dtos.orchestrator.releases import ProductInput, RefreshInput, RefreshResult
from dtos.response.payloads import Definition, Health, Product, Release
from dtos.service.releases import ProductQuery, RefreshCommand
from orchestrator.api.v1.abstraction import IV1Orchestrator
from services.releases import ReleaseService


def public_release(release, response_type) -> Release:
    return response_type(id=release.id, artifacts=dict(release.artifacts))


class HealthOrchestrator(IV1Orchestrator[ReleaseService]):
    health_dto = DTODependency(Health)

    @IV1Orchestrator.step(__name__, "orchestrator.health")
    def execute(self) -> Health:
        self.service.health()
        return self.health_dto(status="ok")


class ReleaseOrchestrator(IV1Orchestrator[ReleaseService]):
    release_dto = DTODependency(Release)

    @IV1Orchestrator.step(__name__, "orchestrator.release")
    def execute(self) -> Release:
        return public_release(self.service.release(), self.release_dto)


class ProductsOrchestrator(IV1Orchestrator[ReleaseService]):
    definition_dto = DTODependency(Definition)

    @IV1Orchestrator.step(__name__, "orchestrator.products")
    def execute(self) -> dict[str, Definition]:
        return {
            name: self.definition_dto(
                owner=product.owner, dependencies=product.dependencies, grain=product.grain
            )
            for name, product in self.service.products().items()
        }


class ProductOrchestrator(IV1Orchestrator[ReleaseService]):
    product_dto = DTODependency(Product)
    product_query_dto = DTODependency(ProductQuery)

    @IV1Orchestrator.step(__name__, "orchestrator.product")
    def execute(self, query: ProductInput) -> Product:
        # Keep one reader pinned across both queries.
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
    refresh_command_dto = DTODependency(RefreshCommand)
    refresh_result_dto = DTODependency(RefreshResult)
    release_dto = DTODependency(Release)

    @IV1Orchestrator.step(__name__, "orchestrator.refresh")
    def execute(self, body: RefreshInput) -> RefreshResult:
        command = self.refresh_command_dto(products=body.products)
        with self.service.claim(command) as claim:
            if claim.previous is not None:
                return self.refresh_result_dto(
                    release=public_release(claim.previous, self.release_dto), replayed=True
                )
            with self.service.admit(command):
                self.service.prune()
                candidate = self.service.build(command.products)
                release = self.service.publish(candidate, claim.key)
                return self.refresh_result_dto(
                    release=public_release(release, self.release_dto), replayed=False
                )
