from types import MappingProxyType

from dtos.middleware.access import AccessDTO
from dtos.middleware.agent import AgentAccessDTO
from dtos.middleware.api import APIDTO
from dtos.middleware.api_definition import APIDefinitionDTO
from dtos.middleware.request_context.post import PostRequestContext
from dtos.middleware.request_context.pre import PreRequestContext
from dtos.orchestrator.accounts import CreateInput, LoginInput, LogoutInput, ProfileInput, RemoveInput
from dtos.orchestrator.releases import ProductInput, RefreshInput, RefreshResult
from dtos.repository.accounts import InsertSession, InsertUser, PasswordRecord, SessionIdentity
from dtos.repository.releases import ReplayKey, StoredReplay
from dtos.request.accounts import Credentials, NewUser
from dtos.request.refresh import Refresh
from dtos.response.envelope import Envelope
from dtos.response.payloads import Definition, Health, Login, Logout, Product, Release, Removed, User
from dtos.response.payloads import PAYLOADS
from dtos.service.accounts import (
    AccountProfile,
    Authenticate,
    DeleteAccount,
    EndSession,
    IssuedToken,
    Register,
)
from dtos.service.releases import ProductQuery, RefreshClaim, RefreshCommand
from factories.abstraction import IFactory


class DTOFactory(IFactory):
    """Resolve registered types only. Values are always constructed by the consumer."""

    registry = MappingProxyType({key: Envelope[payload] for key, payload in PAYLOADS.items()})
    types = frozenset(
        {
            APIDTO,
            APIDefinitionDTO,
            AccessDTO,
            AccountProfile,
            AgentAccessDTO,
            Authenticate,
            CreateInput,
            Credentials,
            Definition,
            DeleteAccount,
            EndSession,
            Envelope,
            Health,
            InsertSession,
            InsertUser,
            IssuedToken,
            Login,
            LoginInput,
            Logout,
            LogoutInput,
            NewUser,
            PasswordRecord,
            PostRequestContext,
            PreRequestContext,
            Product,
            ProductInput,
            ProductQuery,
            ProfileInput,
            Refresh,
            RefreshClaim,
            RefreshCommand,
            RefreshInput,
            RefreshResult,
            Register,
            Release,
            RemoveInput,
            Removed,
            ReplayKey,
            SessionIdentity,
            StoredReplay,
            User,
        }
    )

    @classmethod
    @IFactory.step(__name__, "dto.get_class")
    def get_class(cls, key):
        if key is None:
            return Envelope[dict]
        if isinstance(key, type):
            if key not in cls.types:
                raise KeyError(key)
            return key
        return cls.registry[key]
