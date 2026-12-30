from fastapi import Request

from dependencies.abstraction import IDependency


@IDependency.step(__name__, "dependencies.accounts")
def accounts(request: Request):
    return request.app.state.services.accounts


@IDependency.step(__name__, "dependencies.releases")
def releases(request: Request):
    return request.app.state.services.releases
