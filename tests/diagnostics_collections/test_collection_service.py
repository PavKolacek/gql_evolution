"""Podrobné testy CollectionService (kolekce a vlastnictví)."""

import dataclasses
import datetime
import types
import uuid

import pytest

from src.DBDefinitions import CollectionModel
from src.ServiceDefinitions.Domain_Collections import errors
from tests.diagnostics_collections.support import (
    OTHER_ID,
    OWNER_ID,
    add_item,
    assert_rejected,
    assert_service_error,
    db_items,
    make_collection,
    patch,
)


def svc(ctx):
    return ctx.Services.CollectionService


# =========================================================================== getLoader
async def test_CollectionService__getLoader__returns_collection_loader(coll_ctx):
    loader = await svc(coll_ctx).getLoader(coll_ctx)
    assert loader is coll_ctx.loaders.CollectionModel
    assert loader.getModel() is CollectionModel


# =========================================================================== EnsureOwner
async def test_CollectionService__EnsureOwner__owner_gets_collection(coll_ctx, coll):
    got = await svc(coll_ctx).EnsureOwner(coll_ctx, coll.id)
    assert got.id == coll.id


async def test_CollectionService__EnsureOwner__accepts_user_object_with_uuid_id(coll_ctx, coll):
    ctx = dataclasses.replace(coll_ctx, user=types.SimpleNamespace(id=OWNER_ID))
    assert (await svc(ctx).EnsureOwner(ctx, coll.id)).id == coll.id


async def test_CollectionService__EnsureOwner__unknown_collection(coll_ctx):
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND, svc(coll_ctx).EnsureOwner(coll_ctx, uuid.uuid4()), "EnsureOwner(neexistující)"
    )


async def test_CollectionService__EnsureOwner__none_id(coll_ctx):
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND, svc(coll_ctx).EnsureOwner(coll_ctx, None), "EnsureOwner(None)"
    )


async def test_CollectionService__EnsureOwner__other_user_is_not_owner(coll_ctx, other_ctx, coll):
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER, svc(other_ctx).EnsureOwner(other_ctx, coll.id), "EnsureOwner(cizí uživatel)"
    )


async def test_CollectionService__EnsureOwner__anonymous_is_not_authenticated(coll_ctx, anon_ctx, coll):
    await assert_service_error(
        errors.NOT_AUTHENTICATED, svc(anon_ctx).EnsureOwner(anon_ctx, coll.id), "EnsureOwner(nepřihlášený)"
    )


# =========================================================================== CreateForUser
async def test_CollectionService__CreateForUser__sets_current_user_as_owner(coll_ctx):
    row = await make_collection(coll_ctx, "Moje")
    assert row.owner_id == OWNER_ID


async def test_CollectionService__CreateForUser__persists_all_fields(coll_ctx):
    row = await make_collection(coll_ctx, "Oblíbené", description="Popis", color="#F5B301")
    loaded = await svc(coll_ctx).ReadById(coll_ctx, row.id)
    assert (loaded.name, loaded.description, loaded.color) == ("Oblíbené", "Popis", "#F5B301")


async def test_CollectionService__CreateForUser__ignores_owner_from_input(coll_ctx):
    row = await svc(coll_ctx).CreateForUser(coll_ctx, CollectionModel(name="Podvrh", owner_id=OTHER_ID))
    assert row.owner_id == OWNER_ID, "Vlastníkem musí být přihlášený uživatel, ne hodnota ze vstupu"


async def test_CollectionService__CreateForUser__keeps_client_generated_id(coll_ctx):
    wanted = uuid.uuid4()
    row = await svc(coll_ctx).CreateForUser(coll_ctx, CollectionModel(id=wanted, name="S id"))
    assert row.id == wanted


async def test_CollectionService__CreateForUser__works_for_string_user_id(coll_ctx):
    ctx = dataclasses.replace(coll_ctx, user={"id": str(OTHER_ID)})
    row = await make_collection(ctx, "Řetězec")
    assert row.owner_id == OTHER_ID


async def test_CollectionService__CreateForUser__anonymous_creates_nothing(coll_ctx, anon_ctx):
    await assert_service_error(
        errors.NOT_AUTHENTICATED,
        svc(anon_ctx).CreateForUser(anon_ctx, CollectionModel(name="Anonym")),
        "CreateForUser(nepřihlášený)",
    )
    assert await svc(coll_ctx).ReadPage(coll_ctx, where={"name": {"_eq": "Anonym"}}) == []


# =========================================================================== UpdateByOwner
async def test_CollectionService__UpdateByOwner__owner_changes_name(coll_ctx, coll):
    updated = await svc(coll_ctx).UpdateByOwner(coll_ctx, patch(coll, name="Přejmenováno"))
    assert updated.name == "Přejmenováno"


async def test_CollectionService__UpdateByOwner__omitted_fields_are_preserved(coll_ctx):
    row = await make_collection(coll_ctx, "A", description="Popis", color="#111111")
    updated = await svc(coll_ctx).UpdateByOwner(coll_ctx, patch(row, name="B"))
    assert (updated.description, updated.color) == ("Popis", "#111111")


async def test_CollectionService__UpdateByOwner__other_user_is_rejected_and_nothing_changes(coll_ctx, other_ctx, coll):
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER,
        svc(other_ctx).UpdateByOwner(other_ctx, patch(coll, name="Cizí zásah")),
        "UpdateByOwner(cizí uživatel)",
    )
    assert (await svc(coll_ctx).ReadById(coll_ctx, coll.id)).name == "Oblíbené"


async def test_CollectionService__UpdateByOwner__unknown_collection(coll_ctx):
    ghost = types.SimpleNamespace(id=uuid.uuid4(), lastchange=datetime.datetime.now(), name="Duch")
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND, svc(coll_ctx).UpdateByOwner(coll_ctx, ghost), "UpdateByOwner(neexistující)"
    )


async def test_CollectionService__UpdateByOwner__anonymous(coll_ctx, anon_ctx, coll):
    await assert_service_error(
        errors.NOT_AUTHENTICATED,
        svc(anon_ctx).UpdateByOwner(anon_ctx, patch(coll, name="x")),
        "UpdateByOwner(nepřihlášený)",
    )


async def test_CollectionService__UpdateByOwner__stale_lastchange_is_rejected(coll_ctx, coll):
    """Optimistic concurrency: zastaralý lastchange nesmí skončit tichým návratem None."""
    stale = coll.lastchange - datetime.timedelta(days=1)
    await assert_rejected(
        svc(coll_ctx).UpdateByOwner(coll_ctx, patch(coll, lastchange=stale, name="Zastaralé")),
        "UpdateByOwner(zastaralý lastchange)",
    )


async def test_CollectionService__UpdateByOwner__cannot_change_owner_id(coll_ctx, coll):
    """BEZPEČNOST: vlastník nesmí přes update (tiše) převést kolekci na jiného uživatele."""
    try:
        await svc(coll_ctx).UpdateByOwner(coll_ctx, patch(coll, owner_id=OTHER_ID))
    except Exception:  # noqa: BLE001 - odmítnutí je také správné chování
        pass
    assert (await svc(coll_ctx).ReadById(coll_ctx, coll.id)).owner_id == OWNER_ID


# =========================================================================== DeleteByOwner
def delete_input(row, **values):
    return types.SimpleNamespace(id=row.id, lastchange=row.lastchange, **values)


async def test_CollectionService__DeleteByOwner__deletes_empty_collection(coll_ctx, coll):
    await svc(coll_ctx).DeleteByOwner(coll_ctx, delete_input(coll))
    assert await svc(coll_ctx).ReadById(coll_ctx, coll.id) is None


async def test_CollectionService__DeleteByOwner__deletes_items_and_collection(coll_ctx, coll, etype):
    for _ in range(3):
        await add_item(coll_ctx, coll.id, etype.id)
    await svc(coll_ctx).DeleteByOwner(coll_ctx, delete_input(coll))
    assert await svc(coll_ctx).ReadById(coll_ctx, coll.id) is None
    assert await db_items(coll_ctx, coll.id) == [], "po smazání kolekce zůstaly osiřelé položky"


async def test_CollectionService__DeleteByOwner__other_user_is_rejected_and_everything_stays(
    coll_ctx, other_ctx, coll, etype
):
    await add_item(coll_ctx, coll.id, etype.id)
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER,
        svc(other_ctx).DeleteByOwner(other_ctx, delete_input(coll)),
        "DeleteByOwner(cizí uživatel)",
    )
    assert await svc(coll_ctx).ReadById(coll_ctx, coll.id) is not None
    assert len(await db_items(coll_ctx, coll.id)) == 1


async def test_CollectionService__DeleteByOwner__unknown_collection(coll_ctx):
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND,
        svc(coll_ctx).DeleteByOwner(coll_ctx, types.SimpleNamespace(id=uuid.uuid4(), lastchange=None)),
        "DeleteByOwner(neexistující)",
    )


async def test_CollectionService__DeleteByOwner__anonymous(coll_ctx, anon_ctx, coll):
    await assert_service_error(
        errors.NOT_AUTHENTICATED, svc(anon_ctx).DeleteByOwner(anon_ctx, delete_input(coll)), "DeleteByOwner(nepřihlášený)"
    )
    assert await svc(coll_ctx).ReadById(coll_ctx, coll.id) is not None


async def test_CollectionService__DeleteByOwner__does_not_touch_other_collections(coll_ctx, coll, etype):
    other_collection = await make_collection(coll_ctx, "Druhá")
    await add_item(coll_ctx, coll.id, etype.id)
    await add_item(coll_ctx, other_collection.id, etype.id)
    await svc(coll_ctx).DeleteByOwner(coll_ctx, delete_input(coll))
    assert await svc(coll_ctx).ReadById(coll_ctx, other_collection.id) is not None
    assert len(await db_items(coll_ctx, other_collection.id)) == 1


async def test_CollectionService__DeleteByOwner__stale_lastchange_is_rejected(coll_ctx, coll):
    """Optimistic concurrency u mazání: zastaralý lastchange má smazání odmítnout."""
    stale = coll.lastchange - datetime.timedelta(days=1)
    await assert_rejected(
        svc(coll_ctx).DeleteByOwner(coll_ctx, types.SimpleNamespace(id=coll.id, lastchange=stale)),
        "DeleteByOwner(zastaralý lastchange)",
    )
    assert await svc(coll_ctx).ReadById(coll_ctx, coll.id) is not None


# =========================================================================== ReadMine
async def test_CollectionService__ReadMine__returns_only_own_collections(coll_ctx, other_ctx):
    mine = await make_collection(coll_ctx, "Moje")
    await make_collection(other_ctx, "Cizí")
    result = await svc(coll_ctx).ReadMine(coll_ctx)
    assert [r.id for r in result] == [mine.id]


async def test_CollectionService__ReadMine__empty_for_user_without_collections(coll_ctx, other_ctx):
    await make_collection(coll_ctx, "Moje")
    assert list(await svc(other_ctx).ReadMine(other_ctx)) == []


async def test_CollectionService__ReadMine__anonymous_is_not_authenticated(coll_ctx, anon_ctx):
    await assert_service_error(
        errors.NOT_AUTHENTICATED, svc(anon_ctx).ReadMine(anon_ctx), "ReadMine(nepřihlášený)"
    )


async def test_CollectionService__ReadMine__fresh_after_new_collection_is_created(coll_ctx):
    """Podezření na cache filter_by: druhé volání musí vidět nově vytvořenou kolekci."""
    first = await make_collection(coll_ctx, "První")
    assert [r.id for r in await svc(coll_ctx).ReadMine(coll_ctx)] == [first.id]
    second = await make_collection(coll_ctx, "Druhá")
    ids = {r.id for r in await svc(coll_ctx).ReadMine(coll_ctx)}
    assert ids == {first.id, second.id}, "ReadMine vrací zastaralý seznam (cache loaderu)"


async def test_CollectionService__ReadMine__fresh_after_collection_is_deleted(coll_ctx):
    keep = await make_collection(coll_ctx, "Zůstane")
    gone = await make_collection(coll_ctx, "Zmizí")
    assert len(await svc(coll_ctx).ReadMine(coll_ctx)) == 2
    await svc(coll_ctx).DeleteByOwner(coll_ctx, delete_input(gone))
    assert [r.id for r in await svc(coll_ctx).ReadMine(coll_ctx)] == [keep.id]