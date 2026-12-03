import datetime
import typing

import strawberry
from uoishelpers.gqlpermissions import OnlyForAuthentized
from uoishelpers.gqlpermissions.LoadDataExtension import LoadDataExtension
from uoishelpers.gqlpermissions.RbacProviderExtension import RbacProviderExtension
from uoishelpers.gqlpermissions.UserRoleProviderExtension import UserRoleProviderExtension
from uoishelpers.resolvers import (
    DeleteError,
    InsertError,
    InputModelMixin,
    PageResolver,
    ScalarResolver,
    UpdateError,
    VectorResolver,
    createInputs2,
)

from src.GraphTypeDefinitions.ApplicationInfo import ApplicationInfo
from src.GraphTypeDefinitions.BaseGQLModel import BaseGQLModel, IDType, Relation
from src.ServiceDefinitions.Domain_Collections import errors

from .permissions import OnlyForOwner

CollectionItemGQLModel = typing.Annotated['CollectionItemGQLModel', strawberry.lazy('.CollectionItemGQLModel')]
CollectionItemInputFilter = typing.Annotated['CollectionItemInputFilter', strawberry.lazy('.CollectionItemGQLModel')]
UserGQLModel = typing.Annotated['UserGQLModel', strawberry.lazy('src.GraphTypeDefinitions.Domain_UG.UserGQLModel')]


@createInputs2
class CollectionInputFilter:
    id: IDType
    name: str
    description: str
    color: str
    owner_id: IDType


@strawberry.federation.type(
    keys=['id'],
    description=(
        'User-defined named collection (list) into which entities of ANY type of the information system '
        '(projects, grant calls, documents, events, ...) can be put, e.g. "Oblíbené", "Projekty k projednání", '
        '"Dokumenty k přečtení", "Zajímavé grantové výzvy". The collection is private to its owner. '
        'Use this type for the collection as a whole (name, colour, owner); use CollectionItemGQLModel for the '
        'individual entries and their order.'
    ),
)
class CollectionGQLModel(BaseGQLModel):
    LoaderName = 'CollectionModel'

    name: typing.Optional[str] = strawberry.field(default=None, description='Name of the collection, e.g. "Oblíbené"', permission_classes=[OnlyForAuthentized, OnlyForOwner])
    description: typing.Optional[str] = strawberry.field(default=None, description='Free text description of the purpose of the collection', permission_classes=[OnlyForAuthentized, OnlyForOwner])
    color: typing.Optional[str] = strawberry.field(default=None, description='Colour of the collection, e.g. "#F5B301"', permission_classes=[OnlyForAuthentized, OnlyForOwner])
    owner_id: typing.Optional[IDType] = strawberry.field(
        default=None,
        description='Id of the user who owns the collection (user_id in the project assignment)',
        permission_classes=[OnlyForAuthentized],
        directives=[Relation(to='UserGQLModel')],
    )

    owner: typing.Optional[UserGQLModel] = strawberry.field(
        description='User who owns the collection',
        permission_classes=[OnlyForAuthentized],
        resolver=ScalarResolver[UserGQLModel](fkey_field_name='owner_id'),
    )
    items: typing.List[CollectionItemGQLModel] = strawberry.field(
        description='Items of the collection, filterable (use itemsOrdered when the order matters)',
        permission_classes=[OnlyForAuthentized, OnlyForOwner],
        resolver=VectorResolver[CollectionItemGQLModel](fkey_field_name='collection_id', whereType=CollectionItemInputFilter),
    )

    @strawberry.field(
        description='Items of the collection sorted by their position (1..n); the order is computed by the service',
        permission_classes=[OnlyForAuthentized, OnlyForOwner],
    )
    async def items_ordered(self, info: ApplicationInfo) -> typing.List[CollectionItemGQLModel]:
        from .CollectionItemGQLModel import CollectionItemGQLModel as ItemModel
        rows = await info.ServiceCtx.Services.CollectionItemService.GetOrdered(info.ServiceCtx, self.id)
        return [ItemModel.from_dataclass(row) for row in rows]


@strawberry.interface(description='Collection queries')
class CollectionQuery:
    collection_by_id: typing.Optional[CollectionGQLModel] = strawberry.field(
        description='Get a collection by id (attributes are visible only to its owner)',
        permission_classes=[OnlyForAuthentized],
        resolver=CollectionGQLModel.load_with_loader,
    )
    collection_page: typing.List[CollectionGQLModel] = strawberry.field(
        description='Get a page of collections, filterable by id, name, description, color and owner_id',
        permission_classes=[OnlyForAuthentized],
        resolver=PageResolver[CollectionGQLModel](whereType=CollectionInputFilter),
    )


@strawberry.input(description='Input type for creating a Collection; the owner is always the current user')
class CollectionInsertGQLModel(InputModelMixin):
    getLoader = CollectionGQLModel.getLoader

    id: typing.Optional[IDType] = strawberry.field(description='Client generated id', default=None)
    name: typing.Optional[str] = strawberry.field(description='Name of the collection', default=None)
    description: typing.Optional[str] = strawberry.field(description='Description of the collection', default=None)
    color: typing.Optional[str] = strawberry.field(description='Colour of the collection, e.g. "#F5B301"', default=None)
    createdby_id: strawberry.Private[IDType] = None
    rbacobject_id: strawberry.Private[IDType] = None
    owner_id: strawberry.Private[IDType] = None


@strawberry.input(description='Input type for updating a Collection; omitted attributes stay unchanged')
class CollectionUpdateGQLModel:
    id: IDType = strawberry.field(description='Collection id')
    lastchange: datetime.datetime = strawberry.field(description='Timestamp of the last known change (optimistic locking)')
    name: typing.Optional[str] = strawberry.field(description='Name of the collection', default=strawberry.UNSET)
    description: typing.Optional[str] = strawberry.field(description='Description of the collection', default=strawberry.UNSET)
    color: typing.Optional[str] = strawberry.field(description='Colour of the collection', default=strawberry.UNSET)
    changedby_id: strawberry.Private[IDType] = None


@strawberry.input(description='Input type for deleting a Collection together with all its items')
class CollectionDeleteGQLModel:
    id: IDType = strawberry.field(description='Collection id')
    lastchange: datetime.datetime = strawberry.field(description='Timestamp of the last known change')


@strawberry.interface(description='Collection mutations (allowed only for the owner of the collection)')
class CollectionMutation:
    @strawberry.mutation(
        description='Create a Collection owned by the current user',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserRoleProviderExtension[InsertError, CollectionGQLModel](),
            RbacProviderExtension[InsertError, CollectionGQLModel](),
        ],
    )
    async def collection_insert(self, info: ApplicationInfo, collection: CollectionInsertGQLModel, rbacobject_id: IDType, user_roles: typing.List[dict]) -> typing.Union[CollectionGQLModel, InsertError[CollectionGQLModel]]:
        collection.rbacobject_id = rbacobject_id
        service = info.ServiceCtx.Services.CollectionService
        return await service.ExecuteServiceMethod(
            service.CreateForUser(ctx=info.ServiceCtx, entity=collection),
            Error=service.CreateErrorCallback(ErrorClass=InsertError[CollectionGQLModel], code=errors.GQL_COLLECTION_INSERT, location='collection_insert', _input=collection),
            OK=CollectionGQLModel.from_dataclass,
        )

    @strawberry.mutation(
        description='Update a Collection; only its owner may do it',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserRoleProviderExtension[UpdateError, CollectionGQLModel](),
            RbacProviderExtension[UpdateError, CollectionGQLModel](),
            LoadDataExtension[UpdateError, CollectionGQLModel](),
        ],
    )
    async def collection_update(self, info: ApplicationInfo, collection: CollectionUpdateGQLModel, db_row: typing.Any, rbacobject_id: IDType, user_roles: typing.List[dict]) -> typing.Union[CollectionGQLModel, UpdateError[CollectionGQLModel]]:
        service = info.ServiceCtx.Services.CollectionService
        return await service.ExecuteServiceMethod(
            service.UpdateByOwner(ctx=info.ServiceCtx, entity=collection),
            Error=service.CreateErrorCallback(ErrorClass=UpdateError[CollectionGQLModel], code=errors.GQL_COLLECTION_UPDATE, location='collection_update', _input=collection, _entity=CollectionGQLModel.from_dataclass(db_row)),
            OK=CollectionGQLModel.from_dataclass,
        )

    @strawberry.mutation(
        description='Delete a Collection including all its items; only its owner may do it',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserRoleProviderExtension[DeleteError, CollectionGQLModel](),
            RbacProviderExtension[DeleteError, CollectionGQLModel](),
            LoadDataExtension[DeleteError, CollectionGQLModel](),
        ],
    )
    async def collection_delete(self, info: ApplicationInfo, collection: CollectionDeleteGQLModel, db_row: typing.Any, rbacobject_id: IDType, user_roles: typing.List[dict]) -> typing.Optional[DeleteError[CollectionGQLModel]]:
        service = info.ServiceCtx.Services.CollectionService
        return await service.ExecuteServiceMethod(
            service.DeleteByOwner(ctx=info.ServiceCtx, entity=collection),
            Error=service.CreateErrorCallback(ErrorClass=DeleteError[CollectionGQLModel], code=errors.GQL_COLLECTION_DELETE, location='collection_delete', _input=collection, _entity=CollectionGQLModel.from_dataclass(db_row)),
            OK=lambda result: None,
        )