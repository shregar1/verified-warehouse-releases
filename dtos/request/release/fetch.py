from dtos.request.release.abstraction import IReleaseRequestDTO


class ReleaseFetchRequestDTO(IReleaseRequestDTO):
    @property
    def entity(self) -> str:
        return "ReleaseFetchRequestDTO"
