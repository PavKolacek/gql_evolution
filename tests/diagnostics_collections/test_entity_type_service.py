"""Podrobné testy EntityTypeService (strom typů entit)."""

import datetime
import types
import uuid

import pytest
import strawberry

from src.DBDefinitions import EntityTypeModel
from src.ServiceDefinitions.Domain_Collections import errors
from tests.diagnostics_collections.support import (
    add_item,
    assert_rejected,
    assert_service_error,
    make_collection,
    make_type,
    patch,
)


def svc(ctx):
    return ctx.Services.EntityTypeService


# =========================================================================== getLoader
async def test_EntityTypeService__getLoader__returns_entity_type_loader(coll_ctx):
    loader = await svc(coll_ctx).getLoader(coll_ctx)
    assert loader is coll_ctx.loaders.EntityTypeModel
    assert loader.getModel() is EntityTypeModel


# =========================================================================== zděděné CRUD
async def test_EntityTypeService__Create__generates_id_and_persists(coll_ctx):
    row = await make_type(coll_ctx, "Projekt")
    assert row.id is not None
    assert row.name == "Projekt"
    loaded = await svc(coll_ctx).ReadById(coll_ctx, row.id)
    assert loaded is not None and loaded.name == "Projekt"


async def test_EntityTypeService__Create__keeps_client_generated_id(coll_ctx):
    wanted = uuid.uuid4()
    row = await svc(coll_ctx).Create(coll_ctx, EntityTypeModel(id=wanted, name="Vlastní id"))
    assert row.id == wanted


async def test_EntityTypeService__ReadById__unknown_id_returns_none(coll_ctx):
    assert await svc(coll_ctx).ReadById(coll_ctx, uuid.uuid4()) is None


async def test_EntityTypeService__ReadPage__filters_by_name(coll_ctx):
    wanted = await make_type(coll_ctx, "Jedinečný název")
    await make_type(coll_ctx, "Jiný")
    page = await svc(coll_ctx).ReadPage(coll_ctx, where={"name": {"_eq": "Jedinečný název"}})
    assert [r.id for r in page] == [wanted.id]


async def test_EntityTypeService__ReadPage__limit_and_skip(coll_ctx):
    for index in range(5):
        await make_type(coll_ctx, f"T{index}")
    assert len(await svc(coll_ctx).ReadPage(coll_ctx, skip=0, limit=2)) == 2
    assert len(await svc(coll_ctx).ReadPage(coll_ctx, skip=4, limit=10)) == 1


async def test_EntityTypeService__Update__changes_name(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "Projekt", parent_id=root.id)
    updated = await svc(coll_ctx).Update(
        coll_ctx,
        EntityTypeModel(id=child.id, lastchange=child.lastchange, name="Projekty", parent_id=root.id),
    )
    assert updated.name == "Projekty"
    assert updated.parent_id == root.id


async def test_EntityTypeService__Delete__removes_row(coll_ctx):
    row = await make_type(coll_ctx, "Smazat")
    await svc(coll_ctx).Delete(coll_ctx, types.SimpleNamespace(id=row.id))
    assert await svc(coll_ctx).ReadById(coll_ctx, row.id) is None


# =========================================================================== EnsureExists
async def test_EntityTypeService__EnsureExists__returns_existing_row(coll_ctx):
    row = await make_type(coll_ctx, "Existuje")
    got = await svc(coll_ctx).EnsureExists(coll_ctx, row.id)
    assert got.id == row.id


async def test_EntityTypeService__EnsureExists__unknown_id_raises_not_found(coll_ctx):
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND,
        svc(coll_ctx).EnsureExists(coll_ctx, uuid.uuid4()),
        "EnsureExists(neexistující id)",
    )


async def test_EntityTypeService__EnsureExists__none_id_raises_not_found(coll_ctx):
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND,
        svc(coll_ctx).EnsureExists(coll_ctx, None),
        "EnsureExists(None)",
    )


# =========================================================================== GetChildren
async def test_EntityTypeService__GetChildren__returns_direct_children(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    a = await make_type(coll_ctx, "A", parent_id=root.id)
    b = await make_type(coll_ctx, "B", parent_id=root.id)
    children = await svc(coll_ctx).GetChildren(coll_ctx, root.id)
    assert {c.id for c in children} == {a.id, b.id}


async def test_EntityTypeService__GetChildren__leaf_has_no_children(coll_ctx):
    leaf = await make_type(coll_ctx, "List")
    assert list(await svc(coll_ctx).GetChildren(coll_ctx, leaf.id)) == []


async def test_EntityTypeService__GetChildren__does_not_return_grandchildren(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "A", parent_id=root.id)
    await make_type(coll_ctx, "A1", parent_id=child.id)
    children = await svc(coll_ctx).GetChildren(coll_ctx, root.id)
    assert [c.id for c in children] == [child.id]


async def test_EntityTypeService__GetChildren__fresh_after_new_child_is_inserted(coll_ctx):
    """Podezření na cache filter_by: druhé volání nesmí vrátit zastaralý (prázdný) výsledek."""
    root = await make_type(coll_ctx, "Entita")
    assert list(await svc(coll_ctx).GetChildren(coll_ctx, root.id)) == []
    child = await make_type(coll_ctx, "Nový potomek", parent_id=root.id)
    children = await svc(coll_ctx).GetChildren(coll_ctx, root.id)
    assert [c.id for c in children] == [child.id], "GetChildren vrací zastaralá data (cache loaderu)"


# =========================================================================== EnsureNoCycle
async def test_EntityTypeService__EnsureNoCycle__unrelated_parent_is_ok(coll_ctx):
    a = await make_type(coll_ctx, "A")
    b = await make_type(coll_ctx, "B")
    assert await svc(coll_ctx).EnsureNoCycle(coll_ctx, a.id, b.id) is None


async def test_EntityTypeService__EnsureNoCycle__none_parent_is_ok(coll_ctx):
    a = await make_type(coll_ctx, "A")
    assert await svc(coll_ctx).EnsureNoCycle(coll_ctx, a.id, None) is None


async def test_EntityTypeService__EnsureNoCycle__self_as_parent_is_cycle(coll_ctx):
    a = await make_type(coll_ctx, "A")
    await assert_service_error(
        errors.ENTITY_TYPE_CYCLE, svc(coll_ctx).EnsureNoCycle(coll_ctx, a.id, a.id), "typ jako vlastní rodič"
    )


async def test_EntityTypeService__EnsureNoCycle__child_as_parent_is_cycle(coll_ctx):
    a = await make_type(coll_ctx, "A")
    b = await make_type(coll_ctx, "B", parent_id=a.id)
    await assert_service_error(
        errors.ENTITY_TYPE_CYCLE, svc(coll_ctx).EnsureNoCycle(coll_ctx, a.id, b.id), "potomek jako rodič"
    )


async def test_EntityTypeService__EnsureNoCycle__grandchild_as_parent_is_cycle(coll_ctx):
    a = await make_type(coll_ctx, "A")
    b = await make_type(coll_ctx, "B", parent_id=a.id)
    c = await make_type(coll_ctx, "C", parent_id=b.id)
    await assert_service_error(
        errors.ENTITY_TYPE_CYCLE, svc(coll_ctx).EnsureNoCycle(coll_ctx, a.id, c.id), "vnuk jako rodič"
    )


async def test_EntityTypeService__EnsureNoCycle__detects_preexisting_loop_in_data(coll_ctx):
    """Ochrana proti nekonečné smyčce, když už je ve stromu cyklus (visited větev)."""
    a = await make_type(coll_ctx, "A")
    b = await make_type(coll_ctx, "B", parent_id=a.id)
    # obejdeme kontrolu cyklů: čistý Update z BaseService vytvoří smyčku A -> B -> A
    await svc(coll_ctx).Update(
        coll_ctx, EntityTypeModel(id=a.id, lastchange=a.lastchange, name="A", parent_id=b.id)
    )
    outsider = await make_type(coll_ctx, "Cizí")
    await assert_service_error(
        errors.ENTITY_TYPE_CYCLE,
        svc(coll_ctx).EnsureNoCycle(coll_ctx, outsider.id, a.id),
        "existující smyčka v datech",
    )


async def test_EntityTypeService__EnsureNoCycle__unknown_parent_is_not_found(coll_ctx):
    """Neexistující rodič by měl být odmítnut (jinak vznikne osiřelý odkaz / FK chyba v Postgresu)."""
    a = await make_type(coll_ctx, "A")
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND,
        svc(coll_ctx).EnsureNoCycle(coll_ctx, a.id, uuid.uuid4()),
        "EnsureNoCycle(neexistující rodič)",
    )


# =========================================================================== UpdateType
async def test_EntityTypeService__UpdateType__changes_name_only(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "Projekt", parent_id=root.id)
    updated = await svc(coll_ctx).UpdateType(coll_ctx, patch(child, name="Projekty"))
    assert updated.name == "Projekty"


async def test_EntityTypeService__UpdateType__moves_under_unrelated_parent(coll_ctx):
    a = await make_type(coll_ctx, "A")
    b = await make_type(coll_ctx, "B")
    updated = await svc(coll_ctx).UpdateType(coll_ctx, patch(a, parent_id=b.id))
    assert updated.parent_id == b.id


async def test_EntityTypeService__UpdateType__self_as_parent_is_cycle(coll_ctx):
    a = await make_type(coll_ctx, "A")
    await assert_service_error(
        errors.ENTITY_TYPE_CYCLE, svc(coll_ctx).UpdateType(coll_ctx, patch(a, parent_id=a.id)), "UpdateType(rodič=já)"
    )


async def test_EntityTypeService__UpdateType__descendant_as_parent_is_cycle(coll_ctx):
    a = await make_type(coll_ctx, "A")
    b = await make_type(coll_ctx, "B", parent_id=a.id)
    await assert_service_error(
        errors.ENTITY_TYPE_CYCLE, svc(coll_ctx).UpdateType(coll_ctx, patch(a, parent_id=b.id)), "UpdateType(rodič=potomek)"
    )
    unchanged = await svc(coll_ctx).ReadById(coll_ctx, a.id)
    assert unchanged.parent_id is None


async def test_EntityTypeService__UpdateType__unset_parent_keeps_parent(coll_ctx):
    """GraphQL update input má pro vynechané pole strawberry.UNSET. To není None a nesmí se brát jako nový rodič."""
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "Projekt", parent_id=root.id)
    updated = await svc(coll_ctx).UpdateType(
        coll_ctx, patch(child, name="Přejmenováno", parent_id=strawberry.UNSET)
    )
    assert updated.name == "Přejmenováno"
    assert updated.parent_id == root.id, "parent_id=UNSET nesmí změnit rodiče"


async def test_EntityTypeService__UpdateType__none_parent_makes_type_root(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "Projekt", parent_id=root.id)
    updated = await svc(coll_ctx).UpdateType(coll_ctx, patch(child, parent_id=None))
    assert updated.parent_id is None, "parent_id=None měl typ udělat kořenem stromu"


async def test_EntityTypeService__UpdateType__unknown_parent_is_rejected(coll_ctx):
    a = await make_type(coll_ctx, "A")
    await assert_rejected(
        svc(coll_ctx).UpdateType(coll_ctx, patch(a, parent_id=uuid.uuid4())), "UpdateType(neexistující rodič)"
    )


async def test_EntityTypeService__UpdateType__unknown_id_is_rejected(coll_ctx):
    ghost = types.SimpleNamespace(id=uuid.uuid4(), lastchange=datetime.datetime.now(), name="Duch")
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND, svc(coll_ctx).UpdateType(coll_ctx, ghost), "UpdateType(neexistující id)"
    )


async def test_EntityTypeService__UpdateType__stale_lastchange_is_rejected(coll_ctx):
    row = await make_type(coll_ctx, "A")
    stale = row.lastchange - datetime.timedelta(days=1)
    await assert_rejected(
        svc(coll_ctx).UpdateType(coll_ctx, patch(row, lastchange=stale, name="Zastaralé")),
        "UpdateType(zastaralý lastchange)",
    )


# =========================================================================== DeleteType
async def test_EntityTypeService__DeleteType__deletes_unused_leaf(coll_ctx):
    row = await make_type(coll_ctx, "Nepoužitý")
    await svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=row.id))
    assert await svc(coll_ctx).ReadById(coll_ctx, row.id) is None


async def test_EntityTypeService__DeleteType__type_with_children_is_in_use(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    await make_type(coll_ctx, "Potomek", parent_id=root.id)
    await assert_service_error(
        errors.ENTITY_TYPE_IN_USE, svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=root.id)), "DeleteType(má potomky)"
    )
    assert await svc(coll_ctx).ReadById(coll_ctx, root.id) is not None


async def test_EntityTypeService__DeleteType__type_used_by_item_is_in_use(coll_ctx, coll, etype):
    await add_item(coll_ctx, coll.id, etype.id)
    await assert_service_error(
        errors.ENTITY_TYPE_IN_USE,
        svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=etype.id)),
        "DeleteType(používá položka)",
    )
    assert await svc(coll_ctx).ReadById(coll_ctx, etype.id) is not None


async def test_EntityTypeService__DeleteType__unused_after_item_removed(coll_ctx, coll, etype):
    """Po odebrání poslední položky musí jít typ smazat (kontrola použití nesmí číst z cache)."""
    item = await add_item(coll_ctx, coll.id, etype.id)
    await assert_service_error(
        errors.ENTITY_TYPE_IN_USE,
        svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=etype.id)),
        "DeleteType (1. pokus, typ je použit)",
    )
    await coll_ctx.Services.CollectionItemService.RemoveItem(coll_ctx, types.SimpleNamespace(id=item.id))
    await svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=etype.id))
    assert await svc(coll_ctx).ReadById(coll_ctx, etype.id) is None


async def test_EntityTypeService__DeleteType__child_can_be_deleted_parent_stays(coll_ctx):
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "Potomek", parent_id=root.id)
    await svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=child.id))
    assert await svc(coll_ctx).ReadById(coll_ctx, child.id) is None
    assert await svc(coll_ctx).ReadById(coll_ctx, root.id) is not None


async def test_EntityTypeService__DeleteType__parent_deletable_after_last_child_deleted(coll_ctx):
    """Kontrola potomků nesmí číst zastaralou cache po smazání potomka."""
    root = await make_type(coll_ctx, "Entita")
    child = await make_type(coll_ctx, "Potomek", parent_id=root.id)
    await assert_service_error(
        errors.ENTITY_TYPE_IN_USE,
        svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=root.id)),
        "DeleteType(rodič, 1. pokus)",
    )
    await svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=child.id))
    await svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=root.id))
    assert await svc(coll_ctx).ReadById(coll_ctx, root.id) is None


async def test_EntityTypeService__DeleteType__unknown_id_is_rejected(coll_ctx):
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND,
        svc(coll_ctx).DeleteType(coll_ctx, types.SimpleNamespace(id=uuid.uuid4())),
        "DeleteType(neexistující id)",
    )