from dtos.request.product.abstraction import IProductRequestDTO


class ProductListRequestDTO(IProductRequestDTO):
    @property
    def entity(self) -> str:
        return "ProductListRequestDTO"
