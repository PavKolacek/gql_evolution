"""Pomocné funkce pro diagnostické testy domény Collections.

Žádné testy zde nejsou. Soubor záměrně nezačíná na ``test_``.
"""

from __future__ import annotations

import dataclasses
import uuid

import pytest
from sqlalchemy import select

from src.DBDefinitions import CollectionItemModel, CollectionModel, EntityTypeModel
from src.ServiceDefinitions.BaseService import ServiceExceptionWithCode

OWNER_ID = uuid.UUID("aaaaaaaa-0000-4000-8000-000000000001")
OTHER_ID = uuid.UUID("bbbbbbbb-0000-4000-8000-000000000002")


# --------------------------------------------------------------------------- kontext
def as_user(ctx, user_id):
    """Kopie ServiceContext (stejná session i loadery) s jiným uživatelem; None = nepřihlášený."""
    user = None if user_id is None else {"id": str(user_id)}
    return dataclasses.replace(ctx, user=user)


def patch(row, **values):
    """Simuluje GraphQL update vstup: nastaveno je jen to, co předáme.

    Co nepředáme, na objektu vůbec není (stejný princip jako PatchInput v tests/services/test_tag_type_service.py).
    """
    attrs = {"id": row.id, "lastchange": row.lastchange}
    attrs.update(values)
    return type("PatchInput", (), attrs)()


# --------------------------------------------------------------------------- asserty
async def assert_service_error(expected_code, awaitable, what: str = ""):
    """Očekává ServiceExceptionWithCode s konkrétním kódem a jasně popíše, co se stalo jinak."""
    try:
        result = await awaitable
    except ServiceExceptionWithCode as exc:
        assert exc.code == expected_code, (
            f"{what}: vyhozena ServiceExceptionWithCode, ale s kódem {exc.code!r}, "
            f"očekáván {expected_code!r} (msg={exc})"
        )
        return exc
    except Exception as exc:  # noqa: BLE001 - diagnostika, chceme vidět cokoliv
        pytest.fail(f"{what}: očekávána chyba s kódem {expected_code!r}, "
                    f"ale vyhozena neošetřená {type(exc).__name__}: {exc}")
    pytest.fail(f"{what}: očekávána chyba s kódem {expected_code!r}, "
                f"ale operace proběhla a vrátila {result!r}")


async def assert_rejected(awaitable, what: str = ""):
    """Očekává jakoukoliv ServiceExceptionWithCode (kód není podstatný, jen že operace byla odmítnuta)."""
    try:
        result = await awaitable
    except ServiceExceptionWithCode as exc:
        return exc
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"{what}: očekávána ServiceExceptionWithCode, vyhozena {type(exc).__name__}: {exc}")
    pytest.fail(f"{what}: operace měla být odmítnuta, ale proběhla a vrátila {result!r}")


# --------------------------------------------------------------------------- tovární funkce
async def make_type(ctx, name="Typ", parent_id=None):
    return await ctx.Services.EntityTypeService.Create(
        ctx, EntityTypeModel(name=name, parent_id=parent_id)
    )


async def make_collection(ctx, name="Kolekce", **values):
    return await ctx.Services.CollectionService.CreateForUser(
        ctx, CollectionModel(name=name, **values)
    )


async def add_item(ctx, collection_id, type_id, entity_id=None, position=None):
    """Přidání položky přes doménovou metodu AddItem (se všemi kontrolami)."""
    entity = CollectionItemModel(
        collection_id=collection_id,
        entity_id=entity_id or uuid.uuid4(),
        entity_type_id=type_id,
        position=position,
    )
    return await ctx.Services.CollectionItemService.AddItem(ctx, entity)


async def add_raw_item(ctx, collection_id, type_id, position, entity_id=None):
    """Vložení položky přímo přes Create (obchází AddItem), pro simulaci 'špatných' dat."""
    entity = CollectionItemModel(
        collection_id=collection_id,
        entity_id=entity_id or uuid.uuid4(),
        entity_type_id=type_id,
        position=position,
    )
    return await ctx.Services.CollectionItemService.Create(ctx, entity)


async def fill(ctx, collection, etype, count):
    return [await add_item(ctx, collection.id, etype.id) for _ in range(count)]


# --------------------------------------------------------------------------- čtení přímo z DB
async def db_items(ctx, collection_id):
    """Položky kolekce přímo ze session (mimo loader cache)."""
    model = CollectionItemModel
    statement = (
        select(model)
        .where(model.collection_id == collection_id)
        .execution_options(populate_existing=True)
    )
    return list((await ctx.session.execute(statement)).scalars().all())


async def db_positions(ctx, collection_id):
    rows = await db_items(ctx, collection_id)
    return sorted((r.position for r in rows), key=lambda p: (p is None, p or 0))


async def ordered_ids(ctx, collection_id):
    rows = await ctx.Services.CollectionItemService.GetOrdered(ctx, collection_id)
    return [r.id for r in rows]


async def ordered_positions(ctx, collection_id):
    rows = await ctx.Services.CollectionItemService.GetOrdered(ctx, collection_id)
    return [r.position for r in rows]