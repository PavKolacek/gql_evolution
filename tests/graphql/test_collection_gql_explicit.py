"""Explicitní GraphQL testy domény Collections (EntityType, Collection, CollectionItem)."""

from __future__ import annotations

import uuid

import pytest

from src.GraphTypeDefinitions.Domain_Collections.permissions import ENTITY_TYPE_ADMIN_ROLES
from src.ServiceDefinitions.Domain_Collections import errors
from tests.support.asserts import assert_delete, assert_insert, assert_read, assert_typename_with_error, assert_update


def make_user(role_name: str | None = None) -> dict:
    roles = [] if role_name is None else [{"name": role_name, "roletype": {"name": role_name}, "valid": True}]
    return {"id": str(uuid.uuid4()), "name": "pytest collection user", "email": "pytest@example.test", "roles": roles}


ADMIN = make_user(ENTITY_TYPE_ADMIN_ROLES[0])


@pytest.fixture
def AsUser(WhoAmIExtensionOverride):
    """Přepne uživatele, za kterého se provádějí další GraphQL operace."""

    def as_user(user: dict) -> None:
        WhoAmIExtensionOverride.set_user(user)

    yield as_user
    WhoAmIExtensionOverride.reset()


ENTITY_TYPE_INSERT = """
mutation EntityTypeInsert($entityType: EntityTypeInsertGQLModel!) {
  entityTypeInsert(entityType: $entityType) {
    __typename
    ... on EntityTypeGQLModel { id name nameEn parentId lastchange parent { id name } }
    ... on EntityTypeGQLModelInsertError { msg code location }
  }
}
"""

ENTITY_TYPE_UPDATE = """
mutation EntityTypeUpdate($entityType: EntityTypeUpdateGQLModel!) {
  entityTypeUpdate(entityType: $entityType) {
    __typename
    ... on EntityTypeGQLModel { id name nameEn parentId lastchange }
    ... on EntityTypeGQLModelUpdateError { msg code location }
  }
}
"""

ENTITY_TYPE_DELETE = """
mutation EntityTypeDelete($entityType: EntityTypeDeleteGQLModel!) {
  entityTypeDelete(entityType: $entityType) {
    __typename
    ... on EntityTypeGQLModelDeleteError { msg code location }
  }
}
"""

COLLECTION_INSERT = """
mutation CollectionInsert($collection: CollectionInsertGQLModel!) {
  collectionInsert(collection: $collection) {
    __typename
    ... on CollectionGQLModel { id name description color ownerId lastchange }
    ... on CollectionGQLModelInsertError { msg code location }
  }
}
"""

COLLECTION_UPDATE = """
mutation CollectionUpdate($collection: CollectionUpdateGQLModel!) {
  collectionUpdate(collection: $collection) {
    __typename
    ... on CollectionGQLModel { id name color lastchange }
    ... on CollectionGQLModelUpdateError { msg code location }
  }
}
"""

COLLECTION_DELETE = """
mutation CollectionDelete($collection: CollectionDeleteGQLModel!) {
  collectionDelete(collection: $collection) {
    __typename
    ... on CollectionGQLModelDeleteError { msg code location }
  }
}
"""

ITEM_INSERT = """
mutation CollectionItemInsert($collectionItem: CollectionItemInsertGQLModel!) {
  collectionItemInsert(collectionItem: $collectionItem) {
    __typename
    ... on CollectionItemGQLModel { id collectionId entityId entityTypeId ownerId position lastchange entityType { id name } }
    ... on CollectionItemGQLModelInsertError { msg code location }
  }
}
"""

ITEM_UPDATE = """
mutation CollectionItemUpdate($collectionItem: CollectionItemUpdateGQLModel!) {
  collectionItemUpdate(collectionItem: $collectionItem) {
    __typename
    ... on CollectionItemGQLModel { id position lastchange }
    ... on CollectionItemGQLModelUpdateError { msg code location }
  }
}
"""

ITEM_DELETE = """
mutation CollectionItemDelete($collectionItem: CollectionItemDeleteGQLModel!) {
  collectionItemDelete(collectionItem: $collectionItem) {
    __typename
    ... on CollectionItemGQLModelDeleteError { msg code location }
  }
}
"""

ORDERED_ITEMS = """
query Ordered($id: UUID!) {
  collectionById(id: $id) { __typename id lastchange itemsOrdered { id position entityId } }
}
"""


async def insert_entity_type(execute, **values):
    return assert_insert(await execute(ENTITY_TYPE_INSERT, {"entityType": {"id": str(uuid.uuid4()), **values}}))


async def insert_collection(execute, **values):
    return assert_insert(await execute(COLLECTION_INSERT, {"collection": {"id": str(uuid.uuid4()), **values}}))


async def insert_item(execute, collection_id, type_id, entity_id=None, **values):
    return await execute(ITEM_INSERT, {"collectionItem": {
        "collectionId": collection_id, "entityTypeId": type_id,
        "entityId": entity_id or str(uuid.uuid4()), **values}})


@pytest.mark.explicit
@pytest.mark.asyncio
async def test_gql_entity_type_tree_crud_explicit(SchemaExecutor, AsUser):
    AsUser(ADMIN)
    root = await insert_entity_type(SchemaExecutor, name="pytest root", nameEn="pytest root en")
    child = await insert_entity_type(SchemaExecutor, name="pytest child", parentId=root["id"])
    assert child["parentId"] == root["id"]
    assert child["parent"] == {"id": root["id"], "name": "pytest root"}

    by_id = await SchemaExecutor(
        "query T($id: UUID!) { entityTypeById(id: $id) { __typename id lastchange children { id name } } }",
        {"id": root["id"]},
    )
    assert [c["id"] for c in assert_read(by_id)["children"]] == [child["id"]]

    page = await SchemaExecutor(
        "query P($where: EntityTypeInputFilter) { entityTypePage(limit: 100, where: $where) { id name } }",
        {"where": {"parent_id": {"_eq": root["id"]}}},
    )
    assert page.get("errors") is None
    assert [row["id"] for row in page["data"]["entityTypePage"]] == [child["id"]]

    # Strom nesmí obsahovat cyklus.
    cycle = await SchemaExecutor(ENTITY_TYPE_UPDATE, {"entityType": {"id": root["id"], "lastchange": root["lastchange"], "parentId": child["id"]}})
    assert_typename_with_error(cycle, code=errors.ENTITY_TYPE_CYCLE)

    # Kořen s potomky nelze smazat.
    blocked = await SchemaExecutor(ENTITY_TYPE_DELETE, {"entityType": {"id": root["id"], "lastchange": root["lastchange"]}})
    assert_typename_with_error(blocked, code=errors.ENTITY_TYPE_IN_USE)

    # Update beze změny rodiče (parentId vynechán = UNSET) projde a nameEn zůstane.
    updated = assert_update(await SchemaExecutor(ENTITY_TYPE_UPDATE, {"entityType": {"id": root["id"], "lastchange": root["lastchange"], "name": "pytest root updated"}}))
    assert updated["name"] == "pytest root updated"
    assert updated["nameEn"] == "pytest root en"

    assert_delete(await SchemaExecutor(ENTITY_TYPE_DELETE, {"entityType": {"id": child["id"], "lastchange": child["lastchange"]}}))
    assert_delete(await SchemaExecutor(ENTITY_TYPE_DELETE, {"entityType": {"id": root["id"], "lastchange": updated["lastchange"]}}))


@pytest.mark.explicit
@pytest.mark.asyncio
async def test_gql_entity_type_mutations_require_admin_role_explicit(SchemaExecutor, AsUser):
    AsUser(make_user("student"))
    denied = await SchemaExecutor(ENTITY_TYPE_INSERT, {"entityType": {"name": "pytest-denied"}})
    assert_typename_with_error(denied)


@pytest.mark.explicit
@pytest.mark.asyncio
async def test_gql_collection_crud_and_ownership_explicit(SchemaExecutor, AsUser):
    owner, stranger = make_user(), make_user()
    AsUser(owner)

    collection = await insert_collection(SchemaExecutor, name="Oblíbené", description="pytest", color="#F5B301")
    assert collection["ownerId"] == owner["id"]

    page = await SchemaExecutor(
        "query P($where: CollectionInputFilter) { collectionPage(limit: 100, where: $where) { id name } }",
        {"where": {"owner_id": {"_eq": owner["id"]}, "name": {"_eq": "Oblíbené"}}},
    )
    assert page.get("errors") is None
    assert collection["id"] in [row["id"] for row in page["data"]["collectionPage"]]

    # Cizí uživatel kolekci měnit ani mazat nesmí.
    AsUser(stranger)
    not_owner = await SchemaExecutor(COLLECTION_UPDATE, {"collection": {"id": collection["id"], "lastchange": collection["lastchange"], "name": "ukradeno"}})
    assert_typename_with_error(not_owner, code=errors.COLLECTION_NOT_OWNER)
    not_owner_delete = await SchemaExecutor(COLLECTION_DELETE, {"collection": {"id": collection["id"], "lastchange": collection["lastchange"]}})
    assert_typename_with_error(not_owner_delete, code=errors.COLLECTION_NOT_OWNER)

    # Atributy soukromé kolekce cizinec nevidí (permission OnlyForOwner).
    hidden = await SchemaExecutor("query C($id: UUID!) { collectionById(id: $id) { id name } }", {"id": collection["id"]})
    assert hidden.get("errors")

    AsUser(owner)
    visible = await SchemaExecutor("query C($id: UUID!) { collectionById(id: $id) { __typename id lastchange name } }", {"id": collection["id"]})
    assert assert_read(visible)["name"] == "Oblíbené"

    updated = assert_update(await SchemaExecutor(COLLECTION_UPDATE, {"collection": {"id": collection["id"], "lastchange": collection["lastchange"], "name": "Oblíbené 2"}}))
    assert updated["name"] == "Oblíbené 2"
    assert_delete(await SchemaExecutor(COLLECTION_DELETE, {"collection": {"id": collection["id"], "lastchange": updated["lastchange"]}}))


@pytest.mark.explicit
@pytest.mark.asyncio
async def test_gql_collection_items_add_move_remove_explicit(SchemaExecutor, AsUser):
    """Scénář ze zadání: kolekce s položkami různých typů, přidávání, řazení a odebírání."""
    AsUser(ADMIN)
    project_type = await insert_entity_type(SchemaExecutor, name="pytest Projekt")
    grant_type = await insert_entity_type(SchemaExecutor, name="pytest Grant")

    AsUser(make_user())
    collection = await insert_collection(SchemaExecutor, name="Oblíbené")

    first = assert_insert(await insert_item(SchemaExecutor, collection["id"], project_type["id"]))
    second = assert_insert(await insert_item(SchemaExecutor, collection["id"], grant_type["id"]))
    third = assert_insert(await insert_item(SchemaExecutor, collection["id"], project_type["id"]))
    assert [first["position"], second["position"], third["position"]] == [1, 2, 3]
    assert third["entityType"] == {"id": project_type["id"], "name": "pytest Projekt"}

    # Stejná entita už v kolekci je.
    duplicate = await insert_item(SchemaExecutor, collection["id"], project_type["id"], entity_id=first["entityId"])
    assert_typename_with_error(duplicate, code=errors.ITEM_DUPLICATE_ENTITY)

    # Pozice mimo rozsah.
    out_of_range = await insert_item(SchemaExecutor, collection["id"], project_type["id"], position=99)
    assert_typename_with_error(out_of_range, code=errors.ITEM_INVALID_POSITION)

    # Vložení doprostřed posune ostatní.
    inserted_first = assert_insert(await insert_item(SchemaExecutor, collection["id"], grant_type["id"], position=1))
    ordered = assert_read(await SchemaExecutor(ORDERED_ITEMS, {"id": collection["id"]}))["itemsOrdered"]
    assert [i["position"] for i in ordered] == [1, 2, 3, 4]
    assert ordered[0]["id"] == inserted_first["id"]

    # Přesun poslední položky na začátek.
    moved = assert_update(await SchemaExecutor(ITEM_UPDATE, {"collectionItem": {"id": third["id"], "lastchange": third["lastchange"], "position": 1}}))
    assert moved["position"] == 1
    ordered = assert_read(await SchemaExecutor(ORDERED_ITEMS, {"id": collection["id"]}))["itemsOrdered"]
    assert ordered[0]["id"] == third["id"]
    assert [i["position"] for i in ordered] == [1, 2, 3, 4]

    bad_move = await SchemaExecutor(ITEM_UPDATE, {"collectionItem": {"id": third["id"], "lastchange": moved["lastchange"], "position": 50}})
    assert_typename_with_error(bad_move, code=errors.ITEM_INVALID_POSITION)

    # Odebrání zacelí mezeru v pozicích.
    assert_delete(await SchemaExecutor(ITEM_DELETE, {"collectionItem": {"id": first["id"], "lastchange": first["lastchange"]}}))
    ordered = assert_read(await SchemaExecutor(ORDERED_ITEMS, {"id": collection["id"]}))["itemsOrdered"]
    assert [i["position"] for i in ordered] == [1, 2, 3]

    # Filtr na vektorový atribut items.
    filtered = await SchemaExecutor(
        "query F($id: UUID!, $where: CollectionItemInputFilter) { collectionById(id: $id) { id lastchange items(where: $where) { id position } } }",
        {"id": collection["id"], "where": {"position": {"_eq": 1}}},
    )
    assert filtered.get("errors") is None
    assert [i["position"] for i in filtered["data"]["collectionById"]["items"]] == [1]

    # Smazání kolekce smaže i její položky.
    current = assert_read(await SchemaExecutor(ORDERED_ITEMS, {"id": collection["id"]}))
    assert_delete(await SchemaExecutor(COLLECTION_DELETE, {"collection": {"id": collection["id"], "lastchange": current["lastchange"]}}))

    AsUser(ADMIN)
    for entity_type in (project_type, grant_type):
        assert_delete(await SchemaExecutor(ENTITY_TYPE_DELETE, {"entityType": {"id": entity_type["id"], "lastchange": entity_type["lastchange"]}}))