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
    createInputs2,
)

from src.GraphTypeDefinitions.ApplicationInfo import ApplicationInfo
from src.GraphTypeDefinitions.BaseGQLModel import BaseGQLModel, IDType, Relation
from src.ServiceDefinitions.Domain_Collections import errors

from .permissions import OnlyForOwner

CollectionGQLModel = typing.Annotated['CollectionGQLModel', strawberry.lazy('.CollectionGQLModel')]
EntityTypeGQLModel = typing.Annotated['EntityTypeGQLModel', strawberry.lazy('.EntityTypeGQLModel')]
UserGQLModel = typing.Annotated['UserGQLModel', strawberry.lazy('src.GraphTypeDefinitions.Domain_UG.UserGQLModel')]


@createInputs2
class CollectionItemInputFilter:
    id: IDType
    collection_id: IDType
    entity_id: IDType
    entity_type_id: IDType
    owner_id: IDType
    position: int


@strawberry.federation.type(
    keys=['id'],
    description=(
        'One entry of a collection: a REFERENCE to an entity of any type of the information system '
        '(entityId + entityTypeId, e.g. Project A, Grant B, Document C) with its position in the collection. '
        'The referenced entity itself is owned by another subgraph; resolve it from entityId and entityTypeId. '
        'Use this type for single entries and their order; use CollectionGQLModel for the collection as a whole.'
    ),
)
class CollectionItemGQLModel(BaseGQLModel):
    LoaderName = 'CollectionItemModel'

    collection_id: typing.Optional[IDType] = strawberry.field(
        default=None,
        description='Id of the collection the item belongs to',
        permission_classes=[OnlyForAuthentized, OnlyForOwner],
        directives=[Relation(to='CollectionGQLModel')],
    )
    entity_id: typing.Optional[IDType] = strawberry.field(
        default=None,
        description='Id of the inserted entity (can be an entity of any type)',
        permission_classes=[OnlyForAuthentized, OnlyForOwner],
        directives=[Relation(to='BaseGQLModel')],
    )
    entity_type_id: typing.Optional[IDType] = strawberry.field(
        default=None,
        description='Id of the entity type of the inserted entity (code list of entity types)',
        permission_classes=[OnlyForAuthentized, OnlyForOwner],
        directives=[Relation(to='EntityTypeGQLModel')],
    )
    owner_id: typing.Optional[IDType] = strawberry.field(
        default=None,
        description='Id of the user who owns the item',
        permission_classes=[OnlyForAuthentized],
        directives=[Relation(to='UserGQLModel')],
    )
    position: typing.Optional[int] = strawberry.field(
        default=None,
        description='Order of the item in the collection, 1..n without gaps',
        permission_classes=[OnlyForAuthentized, OnlyForOwner],
    )

    collection: typing.Optional[CollectionGQLModel] = strawberry.field(
        description='Collection the item belongs to',
        permission_classes=[OnlyForAuthentized],
        resolver=ScalarResolver[CollectionGQLModel](fkey_field_name='collection_id'),
    )
    entity_type: typing.Optional[EntityTypeGQLModel] = strawberry.field(
        description='Type of the inserted entity',
        permission_classes=[OnlyForAuthentized],
        resolver=ScalarResolver[EntityTypeGQLModel](fkey_field_name='entity_type_id'),
    )
    owner: typing.Optional[UserGQLModel] = strawberry.field(
        description='User who owns the item',
        permission_classes=[OnlyForAuthentized],
        resolver=ScalarResolver[UserGQLModel](fkey_field_name='owner_id'),
    )


@strawberry.interface(description='CollectionItem queries')
class CollectionItemQuery:
    collection_item_by_id: typing.Optional[CollectionItemGQLModel] = strawberry.field(
        description='Get a collection item by id (attributes are visible only to its owner)',
        permission_classes=[OnlyForAuthentized],
        resolver=CollectionItemGQLModel.load_with_loader,
    )
    collection_item_page: typing.List[CollectionItemGQLModel] = strawberry.field(
        description='Get a page of collection items, filterable by collection_id, entity_id, entity_type_id, owner_id, position',
        permission_classes=[OnlyForAuthentized],
        resolver=PageResolver[CollectionItemGQLModel](whereType=CollectionItemInputFilter),
    )


@strawberry.input(description='Input type for adding an entity to a collection')
class CollectionItemInsertGQLModel(InputModelMixin):
    getLoader = CollectionItemGQLModel.getLoader

    id: typing.Optional[IDType] = strawberry.field(description='Client generated id', default=None)
    collection_id: IDType = strawberry.field(description='Collection to add the entity to (must be owned by the current user)', directives=[Relation(to='CollectionGQLModel')])
    entity_id: IDType = strawberry.field(description='Id of the entity to add', directives=[Relation(to='BaseGQLModel')])
    entity_type_id: IDType = strawberry.field(description='Entity type of the entity to add', directives=[Relation(to='EntityTypeGQLModel')])
    position: typing.Optional[int] = strawberry.field(description='Target position 1..n; empty means the end; following items are shifted', default=None)
    createdby_id: strawberry.Private[IDType] = None
    rbacobject_id: strawberry.Private[IDType] = None
    owner_id: strawberry.Private[IDType] = None


@strawberry.input(description='Input type for moving a collection item to another position')
class CollectionItemUpdateGQLModel:
    id: IDType = strawberry.field(description='Collection item id')
    lastchange: datetime.datetime = strawberry.field(description='Timestamp of the last known change')
    position: int = strawberry.field(description='New position 1..n; the other items are reordered')
    changedby_id: strawberry.Private[IDType] = None


@strawberry.input(description='Input type for removing an item from a collection')
class CollectionItemDeleteGQLModel:
    id: IDType = strawberry.field(description='Collection item id')
    lastchange: datetime.datetime = strawberry.field(description='Timestamp of the last known change')


@strawberry.interface(description='CollectionItem mutations (allowed only for the owner of the collection)')
class CollectionItemMutation:
    from .CollectionGQLModel import CollectionGQLModel

    @strawberry.mutation(
        description='Add an entity to a collection (default: at the end, or at the requested position)',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserRoleProviderExtension[InsertError, CollectionItemGQLModel](),
            RbacProviderExtension[InsertError, CollectionItemGQLModel](),
            LoadDataExtension[InsertError, CollectionItemGQLModel](getLoader=CollectionGQLModel.getLoader, primary_key_name='collection_id'),
        ],
    )
    async def collection_item_insert(self, info: ApplicationInfo, collection_item: CollectionItemInsertGQLModel, db_row: typing.Any, rbacobject_id: IDType, user_roles: typing.List[dict]) -> typing.Union[CollectionItemGQLModel, InsertError[CollectionItemGQLModel]]:
        collection_item.rbacobject_id = rbacobject_id
        service = info.ServiceCtx.Services.CollectionItemService
        return await service.ExecuteServiceMethod(
            service.AddItem(ctx=info.ServiceCtx, entity=collection_item),
            Error=service.CreateErrorCallback(ErrorClass=InsertError[CollectionItemGQLModel], code=errors.GQL_ITEM_INSERT, location='collection_item_insert', _input=collection_item),
            OK=CollectionItemGQLModel.from_dataclass,
        )

    @strawberry.mutation(
        description='Move a collection item to a new position; the other items are reordered',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserRoleProviderExtension[UpdateError, CollectionItemGQLModel](),
            RbacProviderExtension[UpdateError, CollectionItemGQLModel](),
            LoadDataExtension[UpdateError, CollectionItemGQLModel](),
        ],
    )
    async def collection_item_update(self, info: ApplicationInfo, collection_item: CollectionItemUpdateGQLModel, db_row: typing.Any, rbacobject_id: IDType, user_roles: typing.List[dict]) -> typing.Union[CollectionItemGQLModel, UpdateError[CollectionItemGQLModel]]:
        service = info.ServiceCtx.Services.CollectionItemService
        return await service.ExecuteServiceMethod(
            service.MoveItem(ctx=info.ServiceCtx, entity=collection_item, new_position=collection_item.position),
            Error=service.CreateErrorCallback(ErrorClass=UpdateError[CollectionItemGQLModel], code=errors.GQL_ITEM_MOVE, location='collection_item_update', _input=collection_item, _entity=CollectionItemGQLModel.from_dataclass(db_row)),
            OK=CollectionItemGQLModel.from_dataclass,
        )

    @strawberry.mutation(
        description='Remove an item from a collection; the gap in positions is closed',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserRoleProviderExtension[DeleteError, CollectionItemGQLModel](),
            RbacProviderExtension[DeleteError, CollectionItemGQLModel](),
            LoadDataExtension[DeleteError, CollectionItemGQLModel](),
        ],
    )
    async def collection_item_delete(self, info: ApplicationInfo, collection_item: CollectionItemDeleteGQLModel, db_row: typing.Any, rbacobject_id: IDType, user_roles: typing.List[dict]) -> typing.Optional[DeleteError[CollectionItemGQLModel]]:
        service = info.ServiceCtx.Services.CollectionItemService
        return await service.ExecuteServiceMethod(
            service.RemoveItem(ctx=info.ServiceCtx, entity=collection_item),
            Error=service.CreateErrorCallback(ErrorClass=DeleteError[CollectionItemGQLModel], code=errors.GQL_ITEM_DELETE, location='collection_item_delete', _input=collection_item, _entity=CollectionItemGQLModel.from_dataclass(db_row)),
            OK=lambda result: None,
        )