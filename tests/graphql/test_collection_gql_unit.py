"""Unit testy GraphQL vrstvy Collections: mutace delegují na service, permission volá service."""

from __future__ import annotations

import datetime
import types
import uuid

import pytest

from src.GraphTypeDefinitions.Domain_Collections.CollectionGQLModel import (
    CollectionDeleteGQLModel,
    CollectionGQLModel,
    CollectionInsertGQLModel,
    CollectionMutation,
    CollectionUpdateGQLModel,
)
from src.GraphTypeDefinitions.Domain_Collections.CollectionItemGQLModel import (
    CollectionItemDeleteGQLModel,
    CollectionItemGQLModel,
    CollectionItemInsertGQLModel,
    CollectionItemMutation,
    CollectionItemUpdateGQLModel,
)
from src.GraphTypeDefinitions.Domain_Collections.EntityTypeGQLModel import (
    EntityTypeDeleteGQLModel,
    EntityTypeGQLModel,
    EntityTypeInsertGQLModel,
    EntityTypeMutation,
    EntityTypeUpdateGQLModel,
)
from src.GraphTypeDefinitions.Domain_Collections.permissions import OnlyForOwner
from src.ServiceDefinitions.Domain_Collections.CollectionService import CollectionService


class FakeService:
    """Zaznamená volání service metod; ExecuteServiceMethod jen předá výsledek do OK."""

    def __init__(self, result):
        self.result = result
        self.calls = []
        self.error_callbacks = []

    async def ExecuteServiceMethod(self, service_method, *, Error, OK):
        return OK(await service_method)

    def CreateErrorCallback(self, **kwargs):
        self.error_callbacks.append(kwargs)
        return lambda **inner: kwargs

    def _record(self, name):
        async def method(**kwargs):
            self.calls.append((name, kwargs))
            return self.result
        return method

    def __getattr__(self, name):
        if name[0].isupper():
            return self._record(name)
        raise AttributeError(name)


def _row(**extra):
    return types.SimpleNamespace(id=uuid.uuid4(), lastchange=datetime.datetime(2026, 1, 1), **extra)


def _info(**services):
    return types.SimpleNamespace(ServiceCtx=types.SimpleNamespace(Services=types.SimpleNamespace(**services)))


NOW = datetime.datetime(2026, 1, 1)


@pytest.mark.asyncio
async def test_collection_insert_sets_rbac_and_creates_for_user():
    service = FakeService(_row(name='Oblíbené'))
    info = _info(CollectionService=service)
    entity = CollectionInsertGQLModel(name='Oblíbené')
    rbac = uuid.uuid4()

    result = await CollectionMutation().collection_insert(info=info, collection=entity, rbacobject_id=rbac, user_roles=[])

    assert entity.rbacobject_id == rbac
    assert isinstance(result, CollectionGQLModel)
    assert service.calls[0][0] == 'CreateForUser'
    assert service.error_callbacks[-1]['location'] == 'collection_insert'


@pytest.mark.asyncio
async def test_collection_update_and_delete_use_owner_methods():
    row = _row()
    service = FakeService(row)
    info = _info(CollectionService=service)

    updated = await CollectionMutation().collection_update(
        info=info, collection=CollectionUpdateGQLModel(id=row.id, lastchange=NOW), db_row=row, rbacobject_id=uuid.uuid4(), user_roles=[])
    deleted = await CollectionMutation().collection_delete(
        info=info, collection=CollectionDeleteGQLModel(id=row.id, lastchange=NOW), db_row=row, rbacobject_id=uuid.uuid4(), user_roles=[])

    assert isinstance(updated, CollectionGQLModel)
    assert deleted is None
    assert [name for name, _ in service.calls] == ['UpdateByOwner', 'DeleteByOwner']
    assert isinstance(service.error_callbacks[0]['_entity'], CollectionGQLModel)


@pytest.mark.asyncio
async def test_collection_item_mutations_delegate_to_domain_methods():
    row = _row(position=2)
    service = FakeService(row)
    info = _info(CollectionItemService=service)

    insert = CollectionItemInsertGQLModel(collection_id=uuid.uuid4(), entity_id=uuid.uuid4(), entity_type_id=uuid.uuid4())
    inserted = await CollectionItemMutation().collection_item_insert(
        info=info, collection_item=insert, db_row=row, rbacobject_id=uuid.uuid4(), user_roles=[])
    moved = await CollectionItemMutation().collection_item_update(
        info=info, collection_item=CollectionItemUpdateGQLModel(id=row.id, lastchange=NOW, position=1), db_row=row, rbacobject_id=uuid.uuid4(), user_roles=[])
    removed = await CollectionItemMutation().collection_item_delete(
        info=info, collection_item=CollectionItemDeleteGQLModel(id=row.id, lastchange=NOW), db_row=row, rbacobject_id=uuid.uuid4(), user_roles=[])

    assert isinstance(inserted, CollectionItemGQLModel) and isinstance(moved, CollectionItemGQLModel)
    assert removed is None
    assert [name for name, _ in service.calls] == ['AddItem', 'MoveItem', 'RemoveItem']
    assert service.calls[1][1]['new_position'] == 1


@pytest.mark.asyncio
async def test_entity_type_mutations_use_type_aware_service_methods():
    row = _row(name='Projekt')
    service = FakeService(row)
    info = _info(EntityTypeService=service)

    inserted = await EntityTypeMutation().entity_type_insert(info=info, entity_type=EntityTypeInsertGQLModel(name='Projekt'), user_roles=[])
    updated = await EntityTypeMutation().entity_type_update(
        info=info, entity_type=EntityTypeUpdateGQLModel(id=row.id, lastchange=NOW), db_row=row, user_roles=[])
    deleted = await EntityTypeMutation().entity_type_delete(
        info=info, entity_type=EntityTypeDeleteGQLModel(id=row.id, lastchange=NOW), db_row=row, user_roles=[])

    assert isinstance(inserted, EntityTypeGQLModel) and isinstance(updated, EntityTypeGQLModel)
    assert deleted is None
    assert [name for name, _ in service.calls] == ['Create', 'UpdateType', 'DeleteType']


def _permission_info(user):
    ctx = types.SimpleNamespace(user=user, Services=types.SimpleNamespace(CollectionService=CollectionService))
    return types.SimpleNamespace(ServiceCtx=ctx)


def test_only_for_owner_allows_only_the_owner():
    owner_id = uuid.uuid4()
    source = CollectionGQLModel(id=uuid.uuid4(), owner_id=owner_id)
    permission = OnlyForOwner()

    assert permission.has_permission(source, _permission_info({'id': str(owner_id)})) is True
    assert permission.has_permission(source, _permission_info({'id': str(uuid.uuid4())})) is False
    assert permission.has_permission(source, _permission_info(None)) is False
    assert permission.has_permission(None, _permission_info({'id': str(owner_id)})) is False


@pytest.mark.asyncio
async def test_items_ordered_returns_gql_models_in_service_order():
    first, second = _row(position=1), _row(position=2)

    class OrderedService:
        @classmethod
        async def GetOrdered(cls, ctx, collection_id):
            return [first, second]

    info = _info(CollectionItemService=OrderedService)
    collection = CollectionGQLModel(id=uuid.uuid4())

    result = await CollectionGQLModel.items_ordered.base_resolver.wrapped_func(collection, info)

    assert [item.id for item in result] == [first.id, second.id]