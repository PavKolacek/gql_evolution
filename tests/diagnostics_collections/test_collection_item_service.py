"""Podrobné testy CollectionItemService (položky kolekce a jejich pořadí)."""

import types
import uuid

import pytest

from src.DBDefinitions import CollectionItemModel
from src.ServiceDefinitions.Domain_Collections import errors
from tests.diagnostics_collections.support import (
    OWNER_ID,
    add_item,
    add_raw_item,
    assert_service_error,
    db_items,
    db_positions,
    fill,
    make_collection,
    make_type,
    ordered_ids,
    ordered_positions,
)


def svc(ctx):
    return ctx.Services.CollectionItemService


def ref(item):
    """Vstup, jaký posílá GraphQL vrstva pro Remove/Move: stačí id."""
    return types.SimpleNamespace(id=item.id)


# =========================================================================== getLoader
async def test_CollectionItemService__getLoader__returns_item_loader(coll_ctx):
    loader = await svc(coll_ctx).getLoader(coll_ctx)
    assert loader is coll_ctx.loaders.CollectionItemModel
    assert loader.getModel() is CollectionItemModel


# =========================================================================== GetOrdered
async def test_CollectionItemService__GetOrdered__empty_collection(coll_ctx, coll):
    assert await svc(coll_ctx).GetOrdered(coll_ctx, coll.id) == []


async def test_CollectionItemService__GetOrdered__sorted_by_position(coll_ctx, coll, etype):
    c = await add_raw_item(coll_ctx, coll.id, etype.id, 3)
    a = await add_raw_item(coll_ctx, coll.id, etype.id, 1)
    b = await add_raw_item(coll_ctx, coll.id, etype.id, 2)
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, b.id, c.id]


async def test_CollectionItemService__GetOrdered__none_position_goes_last(coll_ctx, coll, etype):
    nothing = await add_raw_item(coll_ctx, coll.id, etype.id, None)
    first = await add_raw_item(coll_ctx, coll.id, etype.id, 1)
    assert await ordered_ids(coll_ctx, coll.id) == [first.id, nothing.id]


async def test_CollectionItemService__GetOrdered__only_items_of_given_collection(coll_ctx, coll, etype):
    other = await make_collection(coll_ctx, "Jiná")
    mine = await add_item(coll_ctx, coll.id, etype.id)
    await add_item(coll_ctx, other.id, etype.id)
    assert await ordered_ids(coll_ctx, coll.id) == [mine.id]


async def test_CollectionItemService__GetOrdered__sees_items_added_after_previous_call(coll_ctx, coll, etype):
    assert await svc(coll_ctx).GetOrdered(coll_ctx, coll.id) == []
    item = await add_item(coll_ctx, coll.id, etype.id)
    assert await ordered_ids(coll_ctx, coll.id) == [item.id]


async def test_CollectionItemService__GetOrdered__returns_list(coll_ctx, coll):
    assert isinstance(await svc(coll_ctx).GetOrdered(coll_ctx, coll.id), list)


# =========================================================================== _set_position
async def test_CollectionItemService___set_position__changes_position_in_db(coll_ctx, coll, etype):
    row = await add_item(coll_ctx, coll.id, etype.id)
    result = await svc(coll_ctx)._set_position(coll_ctx, row, 7)
    assert result.position == 7
    assert await db_positions(coll_ctx, coll.id) == [7]


async def test_CollectionItemService___set_position__same_position_is_noop(coll_ctx, coll, etype):
    row = await add_item(coll_ctx, coll.id, etype.id)
    result = await svc(coll_ctx)._set_position(coll_ctx, row, 1)
    assert result is row
    assert await db_positions(coll_ctx, coll.id) == [1]


async def test_CollectionItemService___set_position__changes_only_given_row(coll_ctx, coll, etype):
    a, b = await fill(coll_ctx, coll, etype, 2)
    await svc(coll_ctx)._set_position(coll_ctx, a, 9)
    assert await ordered_ids(coll_ctx, coll.id) == [b.id, a.id]
    assert await ordered_positions(coll_ctx, coll.id) == [2, 9]


# =========================================================================== _apply_order
async def test_CollectionItemService___apply_order__renumbers_from_one(coll_ctx, coll, etype):
    x = await add_raw_item(coll_ctx, coll.id, etype.id, 5)
    y = await add_raw_item(coll_ctx, coll.id, etype.id, 9)
    z = await add_raw_item(coll_ctx, coll.id, etype.id, 12)
    await svc(coll_ctx)._apply_order(coll_ctx, [x, y, z])
    assert await ordered_ids(coll_ctx, coll.id) == [x.id, y.id, z.id]
    assert await db_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService___apply_order__respects_given_order(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx)._apply_order(coll_ctx, [c, a, b])
    assert await ordered_ids(coll_ctx, coll.id) == [c.id, a.id, b.id]


async def test_CollectionItemService___apply_order__numbers_none_positions(coll_ctx, coll, etype):
    x = await add_raw_item(coll_ctx, coll.id, etype.id, None)
    y = await add_raw_item(coll_ctx, coll.id, etype.id, None)
    await svc(coll_ctx)._apply_order(coll_ctx, [x, y])
    assert await db_positions(coll_ctx, coll.id) == [1, 2]


async def test_CollectionItemService___apply_order__empty_list_is_ok(coll_ctx):
    assert await svc(coll_ctx)._apply_order(coll_ctx, []) is None


# =========================================================================== _load_owned_item
async def test_CollectionItemService___load_owned_item__returns_item_for_owner(coll_ctx, coll, etype):
    item = await add_item(coll_ctx, coll.id, etype.id)
    got = await svc(coll_ctx)._load_owned_item(coll_ctx, item.id)
    assert got.id == item.id


async def test_CollectionItemService___load_owned_item__unknown_item(coll_ctx):
    await assert_service_error(
        errors.ITEM_NOT_FOUND, svc(coll_ctx)._load_owned_item(coll_ctx, uuid.uuid4()), "_load_owned_item(neexistující)"
    )


async def test_CollectionItemService___load_owned_item__other_user_is_not_owner(coll_ctx, other_ctx, coll, etype):
    item = await add_item(coll_ctx, coll.id, etype.id)
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER, svc(other_ctx)._load_owned_item(other_ctx, item.id), "_load_owned_item(cizí)"
    )


async def test_CollectionItemService___load_owned_item__item_with_missing_collection(coll_ctx, etype):
    orphan = await add_raw_item(coll_ctx, uuid.uuid4(), etype.id, 1)
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND, svc(coll_ctx)._load_owned_item(coll_ctx, orphan.id), "_load_owned_item(osiřelá položka)"
    )


# =========================================================================== AddItem
async def test_CollectionItemService__AddItem__first_item_gets_position_one_and_owner(coll_ctx, coll, etype):
    item = await add_item(coll_ctx, coll.id, etype.id)
    assert item.position == 1
    assert item.owner_id == OWNER_ID
    assert item.collection_id == coll.id
    assert item.entity_type_id == etype.id


async def test_CollectionItemService__AddItem__none_position_appends_to_end(coll_ctx, coll, etype):
    items = await fill(coll_ctx, coll, etype, 3)
    assert await ordered_ids(coll_ctx, coll.id) == [i.id for i in items]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService__AddItem__insert_at_first_shifts_others(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    new = await add_item(coll_ctx, coll.id, etype.id, position=1)
    assert await ordered_ids(coll_ctx, coll.id) == [new.id, a.id, b.id, c.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3, 4]


async def test_CollectionItemService__AddItem__insert_in_middle_shifts_following(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    new = await add_item(coll_ctx, coll.id, etype.id, position=2)
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, new.id, b.id, c.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3, 4]


async def test_CollectionItemService__AddItem__position_len_plus_one_is_append(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    new = await add_item(coll_ctx, coll.id, etype.id, position=4)
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, b.id, c.id, new.id]


@pytest.mark.parametrize("bad_position", [0, -1, 5])
async def test_CollectionItemService__AddItem__invalid_position_is_rejected(coll_ctx, coll, etype, bad_position):
    await fill(coll_ctx, coll, etype, 3)
    await assert_service_error(
        errors.ITEM_INVALID_POSITION,
        add_item(coll_ctx, coll.id, etype.id, position=bad_position),
        f"AddItem(position={bad_position}, 3 položky)",
    )


async def test_CollectionItemService__AddItem__invalid_position_changes_nothing(coll_ctx, coll, etype):
    items = await fill(coll_ctx, coll, etype, 3)
    await assert_service_error(
        errors.ITEM_INVALID_POSITION, add_item(coll_ctx, coll.id, etype.id, position=99), "AddItem(position=99)"
    )
    assert await ordered_ids(coll_ctx, coll.id) == [i.id for i in items]
    assert await db_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService__AddItem__missing_entity_id(coll_ctx, coll, etype):
    entity = CollectionItemModel(collection_id=coll.id, entity_id=None, entity_type_id=etype.id)
    await assert_service_error(
        errors.ITEM_ENTITY_MISSING, svc(coll_ctx).AddItem(coll_ctx, entity), "AddItem(entity_id=None)"
    )
    assert await db_items(coll_ctx, coll.id) == []


async def test_CollectionItemService__AddItem__unknown_entity_type(coll_ctx, coll):
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND, add_item(coll_ctx, coll.id, uuid.uuid4()), "AddItem(neexistující typ)"
    )
    assert await db_items(coll_ctx, coll.id) == []


async def test_CollectionItemService__AddItem__none_entity_type(coll_ctx, coll):
    await assert_service_error(
        errors.ENTITY_TYPE_NOT_FOUND, add_item(coll_ctx, coll.id, None), "AddItem(entity_type_id=None)"
    )


async def test_CollectionItemService__AddItem__duplicate_entity_is_rejected(coll_ctx, coll, etype):
    entity_id = uuid.uuid4()
    await add_item(coll_ctx, coll.id, etype.id, entity_id=entity_id)
    await assert_service_error(
        errors.ITEM_DUPLICATE_ENTITY,
        add_item(coll_ctx, coll.id, etype.id, entity_id=entity_id),
        "AddItem(duplicitní entita)",
    )
    assert len(await db_items(coll_ctx, coll.id)) == 1


async def test_CollectionItemService__AddItem__duplicate_does_not_shift_positions(coll_ctx, coll, etype):
    first = await add_item(coll_ctx, coll.id, etype.id)
    await add_item(coll_ctx, coll.id, etype.id)
    await assert_service_error(
        errors.ITEM_DUPLICATE_ENTITY,
        add_item(coll_ctx, coll.id, etype.id, entity_id=first.entity_id, position=1),
        "AddItem(duplicita na pozici 1)",
    )
    assert await db_positions(coll_ctx, coll.id) == [1, 2]


async def test_CollectionItemService__AddItem__same_entity_with_different_type_is_allowed(coll_ctx, coll, etype):
    other_type = await make_type(coll_ctx, "Dokument")
    entity_id = uuid.uuid4()
    await add_item(coll_ctx, coll.id, etype.id, entity_id=entity_id)
    await add_item(coll_ctx, coll.id, other_type.id, entity_id=entity_id)
    assert len(await db_items(coll_ctx, coll.id)) == 2


async def test_CollectionItemService__AddItem__same_entity_in_other_collection_is_allowed(coll_ctx, coll, etype):
    other = await make_collection(coll_ctx, "Jiná")
    entity_id = uuid.uuid4()
    await add_item(coll_ctx, coll.id, etype.id, entity_id=entity_id)
    await add_item(coll_ctx, other.id, etype.id, entity_id=entity_id)
    assert len(await db_items(coll_ctx, other.id)) == 1


async def test_CollectionItemService__AddItem__collection_can_hold_items_of_different_types(coll_ctx, coll, etype):
    grant = await make_type(coll_ctx, "Grantová výzva")
    document = await make_type(coll_ctx, "Dokument")
    await add_item(coll_ctx, coll.id, etype.id)
    await add_item(coll_ctx, coll.id, grant.id)
    await add_item(coll_ctx, coll.id, document.id)
    rows = await svc(coll_ctx).GetOrdered(coll_ctx, coll.id)
    assert [r.entity_type_id for r in rows] == [etype.id, grant.id, document.id]


async def test_CollectionItemService__AddItem__unknown_collection(coll_ctx, etype):
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND, add_item(coll_ctx, uuid.uuid4(), etype.id), "AddItem(neexistující kolekce)"
    )


async def test_CollectionItemService__AddItem__none_collection(coll_ctx, etype):
    await assert_service_error(
        errors.COLLECTION_NOT_FOUND, add_item(coll_ctx, None, etype.id), "AddItem(collection_id=None)"
    )


async def test_CollectionItemService__AddItem__not_owner_is_rejected(coll_ctx, other_ctx, coll, etype):
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER, add_item(other_ctx, coll.id, etype.id), "AddItem(cizí kolekce)"
    )
    assert await db_items(coll_ctx, coll.id) == []


async def test_CollectionItemService__AddItem__anonymous_is_rejected(coll_ctx, anon_ctx, coll, etype):
    await assert_service_error(
        errors.NOT_AUTHENTICATED, add_item(anon_ctx, coll.id, etype.id), "AddItem(nepřihlášený)"
    )


async def test_CollectionItemService__AddItem__owner_from_input_is_overridden(coll_ctx, coll, etype):
    from tests.diagnostics_collections.support import OTHER_ID

    entity = CollectionItemModel(
        collection_id=coll.id, entity_id=uuid.uuid4(), entity_type_id=etype.id, owner_id=OTHER_ID
    )
    item = await svc(coll_ctx).AddItem(coll_ctx, entity)
    assert item.owner_id == OWNER_ID


async def test_CollectionItemService__AddItem__legacy_none_positions_insert_first_keeps_unique_positions(
    coll_ctx, coll, etype
):
    """Stará data bez pozice (None): po vložení na začátek musí mít všechny položky unikátní pozice."""
    await add_raw_item(coll_ctx, coll.id, etype.id, None)
    await add_raw_item(coll_ctx, coll.id, etype.id, None)
    await add_item(coll_ctx, coll.id, etype.id, position=1)
    positions = await db_positions(coll_ctx, coll.id)
    assert positions == [1, 2, 3], f"pozice nejsou unikátní/souvislé: {positions}"


# =========================================================================== RemoveItem
async def test_CollectionItemService__RemoveItem__remove_first_closes_gap(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).RemoveItem(coll_ctx, ref(a))
    assert await ordered_ids(coll_ctx, coll.id) == [b.id, c.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2]


async def test_CollectionItemService__RemoveItem__remove_middle_closes_gap(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).RemoveItem(coll_ctx, ref(b))
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, c.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2]


async def test_CollectionItemService__RemoveItem__remove_last(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).RemoveItem(coll_ctx, ref(c))
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, b.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2]


async def test_CollectionItemService__RemoveItem__remove_only_item_leaves_empty_collection(coll_ctx, coll, etype):
    (only,) = await fill(coll_ctx, coll, etype, 1)
    await svc(coll_ctx).RemoveItem(coll_ctx, ref(only))
    assert await db_items(coll_ctx, coll.id) == []


async def test_CollectionItemService__RemoveItem__unknown_item(coll_ctx):
    await assert_service_error(
        errors.ITEM_NOT_FOUND,
        svc(coll_ctx).RemoveItem(coll_ctx, types.SimpleNamespace(id=uuid.uuid4())),
        "RemoveItem(neexistující)",
    )


async def test_CollectionItemService__RemoveItem__other_user_is_rejected_item_stays(coll_ctx, other_ctx, coll, etype):
    (item,) = await fill(coll_ctx, coll, etype, 1)
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER, svc(other_ctx).RemoveItem(other_ctx, ref(item)), "RemoveItem(cizí)"
    )
    assert len(await db_items(coll_ctx, coll.id)) == 1


async def test_CollectionItemService__RemoveItem__anonymous_is_rejected(coll_ctx, anon_ctx, coll, etype):
    (item,) = await fill(coll_ctx, coll, etype, 1)
    await assert_service_error(
        errors.NOT_AUTHENTICATED, svc(anon_ctx).RemoveItem(anon_ctx, ref(item)), "RemoveItem(nepřihlášený)"
    )


async def test_CollectionItemService__RemoveItem__does_not_touch_other_collections(coll_ctx, coll, etype):
    other = await make_collection(coll_ctx, "Jiná")
    a, _ = await fill(coll_ctx, coll, etype, 2)
    o1, o2 = await fill(coll_ctx, other, etype, 2)
    await svc(coll_ctx).RemoveItem(coll_ctx, ref(a))
    assert await ordered_ids(coll_ctx, other.id) == [o1.id, o2.id]
    assert await ordered_positions(coll_ctx, other.id) == [1, 2]


# =========================================================================== MoveItem
async def test_CollectionItemService__MoveItem__last_to_first(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).MoveItem(coll_ctx, ref(c), new_position=1)
    assert await ordered_ids(coll_ctx, coll.id) == [c.id, a.id, b.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService__MoveItem__first_to_last(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).MoveItem(coll_ctx, ref(a), new_position=3)
    assert await ordered_ids(coll_ctx, coll.id) == [b.id, c.id, a.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService__MoveItem__to_middle(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).MoveItem(coll_ctx, ref(c), new_position=2)
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, c.id, b.id]


async def test_CollectionItemService__MoveItem__same_position_changes_nothing(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).MoveItem(coll_ctx, ref(b), new_position=2)
    assert await ordered_ids(coll_ctx, coll.id) == [a.id, b.id, c.id]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService__MoveItem__single_item_to_position_one(coll_ctx, coll, etype):
    (only,) = await fill(coll_ctx, coll, etype, 1)
    await svc(coll_ctx).MoveItem(coll_ctx, ref(only), new_position=1)
    assert await ordered_positions(coll_ctx, coll.id) == [1]


async def test_CollectionItemService__MoveItem__returns_item_with_new_position(coll_ctx, coll, etype):
    a, b, c = await fill(coll_ctx, coll, etype, 3)
    result = await svc(coll_ctx).MoveItem(coll_ctx, ref(c), new_position=1)
    assert result.id == c.id
    assert result.position == 1


@pytest.mark.parametrize("bad_position", [0, -1, 4])
async def test_CollectionItemService__MoveItem__out_of_range_is_rejected(coll_ctx, coll, etype, bad_position):
    items = await fill(coll_ctx, coll, etype, 3)
    await assert_service_error(
        errors.ITEM_INVALID_POSITION,
        svc(coll_ctx).MoveItem(coll_ctx, ref(items[0]), new_position=bad_position),
        f"MoveItem(new_position={bad_position}, 3 položky)",
    )
    assert await ordered_ids(coll_ctx, coll.id) == [i.id for i in items]
    assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3]


async def test_CollectionItemService__MoveItem__unknown_item(coll_ctx):
    await assert_service_error(
        errors.ITEM_NOT_FOUND,
        svc(coll_ctx).MoveItem(coll_ctx, types.SimpleNamespace(id=uuid.uuid4()), new_position=1),
        "MoveItem(neexistující)",
    )


async def test_CollectionItemService__MoveItem__other_user_is_rejected_order_unchanged(coll_ctx, other_ctx, coll, etype):
    items = await fill(coll_ctx, coll, etype, 3)
    await assert_service_error(
        errors.COLLECTION_NOT_OWNER,
        svc(other_ctx).MoveItem(other_ctx, ref(items[2]), new_position=1),
        "MoveItem(cizí)",
    )
    assert await ordered_ids(coll_ctx, coll.id) == [i.id for i in items]


async def test_CollectionItemService__MoveItem__anonymous_is_rejected(coll_ctx, anon_ctx, coll, etype):
    items = await fill(coll_ctx, coll, etype, 2)
    await assert_service_error(
        errors.NOT_AUTHENTICATED,
        svc(anon_ctx).MoveItem(anon_ctx, ref(items[1]), new_position=1),
        "MoveItem(nepřihlášený)",
    )


async def test_CollectionItemService__MoveItem__does_not_touch_other_collections(coll_ctx, coll, etype):
    other = await make_collection(coll_ctx, "Jiná")
    a, b = await fill(coll_ctx, coll, etype, 2)
    o1, o2 = await fill(coll_ctx, other, etype, 2)
    await svc(coll_ctx).MoveItem(coll_ctx, ref(b), new_position=1)
    assert await ordered_ids(coll_ctx, other.id) == [o1.id, o2.id]


async def test_CollectionItemService__MoveItem__sequence_of_moves_keeps_positions_unique_and_contiguous(
    coll_ctx, coll, etype
):
    items = await fill(coll_ctx, coll, etype, 5)
    model = [i.id for i in items]  # očekávané pořadí vedeme v Pythonu
    for item_index, new_position in [(2, 0), (0, 4), (1, 3), (4, 1), (3, 2)]:
        moved_id = model[item_index]
        model.remove(moved_id)
        model.insert(new_position, moved_id)
        await svc(coll_ctx).MoveItem(coll_ctx, types.SimpleNamespace(id=moved_id), new_position=new_position + 1)
        assert await ordered_ids(coll_ctx, coll.id) == model
        assert await ordered_positions(coll_ctx, coll.id) == [1, 2, 3, 4, 5]


# =========================================================================== DeleteAllInCollection
async def test_CollectionItemService__DeleteAllInCollection__removes_all_items(coll_ctx, coll, etype):
    await fill(coll_ctx, coll, etype, 3)
    await svc(coll_ctx).DeleteAllInCollection(coll_ctx, coll.id)
    assert await db_items(coll_ctx, coll.id) == []


async def test_CollectionItemService__DeleteAllInCollection__empty_collection_is_ok(coll_ctx, coll):
    assert await svc(coll_ctx).DeleteAllInCollection(coll_ctx, coll.id) is None


async def test_CollectionItemService__DeleteAllInCollection__leaves_other_collections(coll_ctx, coll, etype):
    other = await make_collection(coll_ctx, "Jiná")
    await fill(coll_ctx, coll, etype, 2)
    kept = await fill(coll_ctx, other, etype, 2)
    await svc(coll_ctx).DeleteAllInCollection(coll_ctx, coll.id)
    assert await ordered_ids(coll_ctx, other.id) == [i.id for i in kept]


async def test_CollectionItemService__DeleteAllInCollection__repeatable_after_new_inserts(coll_ctx, coll, etype):
    """Podezření na cache filter_by: druhé volání musí smazat i nově přidané položky."""
    await fill(coll_ctx, coll, etype, 2)
    await svc(coll_ctx).DeleteAllInCollection(coll_ctx, coll.id)
    await fill(coll_ctx, coll, etype, 2)
    await svc(coll_ctx).DeleteAllInCollection(coll_ctx, coll.id)
    assert await db_items(coll_ctx, coll.id) == [], "druhé DeleteAllInCollection nesmazalo nové položky (cache loaderu)"


# =========================================================================== scénář ze zadání
async def test_CollectionItemService__Scenario__oblibene_project_grant_document(coll_ctx):
    """Kolekce 'Oblíbené': 1. Project A, 2. Grant B, 3. Document C. Poté přeřazení a odebrání."""
    project_type = await make_type(coll_ctx, "Projekt")
    grant_type = await make_type(coll_ctx, "Grantová výzva")
    document_type = await make_type(coll_ctx, "Dokument")
    favourites = await make_collection(coll_ctx, "Oblíbené", color="#F5B301")

    project_a = await add_item(coll_ctx, favourites.id, project_type.id)
    grant_b = await add_item(coll_ctx, favourites.id, grant_type.id)
    document_c = await add_item(coll_ctx, favourites.id, document_type.id)
    assert await ordered_ids(coll_ctx, favourites.id) == [project_a.id, grant_b.id, document_c.id]

    await svc(coll_ctx).MoveItem(coll_ctx, ref(document_c), new_position=1)
    assert await ordered_ids(coll_ctx, favourites.id) == [document_c.id, project_a.id, grant_b.id]

    await svc(coll_ctx).RemoveItem(coll_ctx, ref(grant_b))
    assert await ordered_ids(coll_ctx, favourites.id) == [document_c.id, project_a.id]
    assert await ordered_positions(coll_ctx, favourites.id) == [1, 2]

    await coll_ctx.Services.CollectionService.DeleteByOwner(
        coll_ctx, types.SimpleNamespace(id=favourites.id, lastchange=favourites.lastchange)
    )
    assert await db_items(coll_ctx, favourites.id) == []