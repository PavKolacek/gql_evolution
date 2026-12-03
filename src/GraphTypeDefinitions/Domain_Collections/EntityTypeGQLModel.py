import datetime
import typing

import strawberry
from uoishelpers.gqlpermissions import OnlyForAuthentized
from uoishelpers.gqlpermissions.LoadDataExtension import LoadDataExtension
from uoishelpers.gqlpermissions.UserAbsoluteAccessControlExtension import UserAbsoluteAccessControlExtension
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
from . import errors

from .permissions import ENTITY_TYPE_ADMIN_ROLES

CollectionItemGQLModel = typing.Annotated['CollectionItemGQLModel', strawberry.lazy('.CollectionItemGQLModel')]
CollectionItemInputFilter = typing.Annotated['CollectionItemInputFilter', strawberry.lazy('.CollectionItemGQLModel')]


@createInputs2
class EntityTypeInputFilter:
    id: IDType
    name: str
    name_en: str
    parent_id: IDType


@strawberry.federation.type(
    keys=['id'],
    description=(
        'Entity type (code list / catalog, organised as a TREE of types) that says what kind of '
        'information-system entity a collection item points to, e.g. Project, Grant call, Document, Event. '
        'Use this type when you need the KINDS of entities that can be put into a collection; '
        'use CollectionItemGQLModel for the concrete entries and CollectionGQLModel for the collections themselves.'
    ),
)
class EntityTypeGQLModel(BaseGQLModel):
    LoaderName = 'EntityTypeModel'

    name: typing.Optional[str] = strawberry.field(default=None, description='Czech name of the entity type, e.g. "Projekt"', permission_classes=[OnlyForAuthentized])
    name_en: typing.Optional[str] = strawberry.field(default=None, description='English name of the entity type, e.g. "Project"', permission_classes=[OnlyForAuthentized])
    path: typing.Optional[str] = strawberry.field(default=None, description='Materialized path in the tree of entity types (not used yet)', permission_classes=[OnlyForAuthentized])
    parent_id: typing.Optional[IDType] = strawberry.field(
        default=None,
        description='Id of the parent entity type; the root of the tree has none',
        permission_classes=[OnlyForAuthentized],
        directives=[Relation(to='EntityTypeGQLModel')],
    )

    parent: typing.Optional['EntityTypeGQLModel'] = strawberry.field(
        description='Parent entity type (one level up in the tree)',
        permission_classes=[OnlyForAuthentized],
        resolver=ScalarResolver['EntityTypeGQLModel'](fkey_field_name='parent_id'),
    )
    children: typing.List['EntityTypeGQLModel'] = strawberry.field(
        description='Child entity types (one level down in the tree), filterable',
        permission_classes=[OnlyForAuthentized],
        resolver=VectorResolver['EntityTypeGQLModel'](fkey_field_name='parent_id', whereType=EntityTypeInputFilter),
    )
    collection_items: typing.List[CollectionItemGQLModel] = strawberry.field(
        description='Collection items whose entity has this type, filterable',
        permission_classes=[OnlyForAuthentized],
        resolver=VectorResolver[CollectionItemGQLModel](fkey_field_name='entity_type_id', whereType=CollectionItemInputFilter),
    )


@strawberry.interface(description='EntityType queries (code list of entity types usable in collections)')
class EntityTypeQuery:
    entity_type_by_id: typing.Optional[EntityTypeGQLModel] = strawberry.field(
        description='Get an entity type by id',
        permission_classes=[OnlyForAuthentized],
        resolver=EntityTypeGQLModel.load_with_loader,
    )
    entity_type_page: typing.List[EntityTypeGQLModel] = strawberry.field(
        description='Get a page of entity types, filterable by id, name, name_en and parent_id',
        permission_classes=[OnlyForAuthentized],
        resolver=PageResolver[EntityTypeGQLModel](whereType=EntityTypeInputFilter),
    )


@strawberry.input(description='Input type for creating an EntityType')
class EntityTypeInsertGQLModel(InputModelMixin):
    getLoader = EntityTypeGQLModel.getLoader

    id: typing.Optional[IDType] = strawberry.field(description='Client generated id', default=None)
    name: typing.Optional[str] = strawberry.field(description='Czech name of the entity type', default=None)
    name_en: typing.Optional[str] = strawberry.field(description='English name of the entity type', default=None)
    parent_id: typing.Optional[IDType] = strawberry.field(
        description='Parent entity type id (empty for a root type)',
        default=None,
        directives=[Relation(to='EntityTypeGQLModel')],
    )
    createdby_id: strawberry.Private[IDType] = None
    rbacobject_id: strawberry.Private[IDType] = None


@strawberry.input(description='Input type for updating an EntityType; omitted attributes stay unchanged')
class EntityTypeUpdateGQLModel:
    id: IDType = strawberry.field(description='Entity type id')
    lastchange: datetime.datetime = strawberry.field(description='Timestamp of the last known change (optimistic locking)')
    name: typing.Optional[str] = strawberry.field(description='Czech name of the entity type', default=strawberry.UNSET)
    name_en: typing.Optional[str] = strawberry.field(description='English name of the entity type', default=strawberry.UNSET)
    parent_id: typing.Optional[IDType] = strawberry.field(
        description='New parent entity type id (null makes the type a root; a cycle is rejected)',
        default=strawberry.UNSET,
        directives=[Relation(to='EntityTypeGQLModel')],
    )
    changedby_id: strawberry.Private[IDType] = None


@strawberry.input(description='Input type for deleting an EntityType (only without children and without collection items)')
class EntityTypeDeleteGQLModel:
    id: IDType = strawberry.field(description='Entity type id')
    lastchange: datetime.datetime = strawberry.field(description='Timestamp of the last known change')


@strawberry.interface(description='EntityType mutations (allowed only for administrators of the code lists)')
class EntityTypeMutation:
    @strawberry.mutation(
        description='Insert an EntityType',
        permission_classes=[OnlyForAuthentized],
        extensions=[UserAbsoluteAccessControlExtension[InsertError, EntityTypeGQLModel](roles=ENTITY_TYPE_ADMIN_ROLES)],
    )
    async def entity_type_insert(self, info: ApplicationInfo, entity_type: EntityTypeInsertGQLModel, user_roles: typing.List[dict]) -> typing.Union[EntityTypeGQLModel, InsertError[EntityTypeGQLModel]]:
        service = info.ServiceCtx.Services.EntityTypeService
        return await service.ExecuteServiceMethod(
            service.Create(ctx=info.ServiceCtx, entity=entity_type),
            Error=service.CreateErrorCallback(ErrorClass=InsertError[EntityTypeGQLModel], code=errors.GQL_ENTITY_TYPE_INSERT, location='entity_type_insert', _input=entity_type),
            OK=EntityTypeGQLModel.from_dataclass,
        )

    @strawberry.mutation(
        description='Update an EntityType (a parent change that would create a cycle is rejected)',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserAbsoluteAccessControlExtension[UpdateError, EntityTypeGQLModel](roles=ENTITY_TYPE_ADMIN_ROLES),
            LoadDataExtension[UpdateError, EntityTypeGQLModel](),
        ],
    )
    async def entity_type_update(self, info: ApplicationInfo, entity_type: EntityTypeUpdateGQLModel, db_row: typing.Any, user_roles: typing.List[dict]) -> typing.Union[EntityTypeGQLModel, UpdateError[EntityTypeGQLModel]]:
        service = info.ServiceCtx.Services.EntityTypeService
        return await service.ExecuteServiceMethod(
            service.UpdateType(ctx=info.ServiceCtx, entity=entity_type),
            Error=service.CreateErrorCallback(ErrorClass=UpdateError[EntityTypeGQLModel], code=errors.GQL_ENTITY_TYPE_UPDATE, location='entity_type_update', _input=entity_type, _entity=EntityTypeGQLModel.from_dataclass(db_row)),
            OK=EntityTypeGQLModel.from_dataclass,
        )

    @strawberry.mutation(
        description='Delete an EntityType (only when it has no child types and no collection items)',
        permission_classes=[OnlyForAuthentized],
        extensions=[
            UserAbsoluteAccessControlExtension[DeleteError, EntityTypeGQLModel](roles=ENTITY_TYPE_ADMIN_ROLES),
            LoadDataExtension[DeleteError, EntityTypeGQLModel](),
        ],
    )
    async def entity_type_delete(self, info: ApplicationInfo, entity_type: EntityTypeDeleteGQLModel, db_row: typing.Any, user_roles: typing.List[dict]) -> typing.Optional[DeleteError[EntityTypeGQLModel]]:
        service = info.ServiceCtx.Services.EntityTypeService
        return await service.ExecuteServiceMethod(
            service.DeleteType(ctx=info.ServiceCtx, entity=entity_type),
            Error=service.CreateErrorCallback(ErrorClass=DeleteError[EntityTypeGQLModel], code=errors.GQL_ENTITY_TYPE_DELETE, location='entity_type_delete', _input=entity_type, _entity=EntityTypeGQLModel.from_dataclass(db_row)),
            OK=lambda result: None,
        )