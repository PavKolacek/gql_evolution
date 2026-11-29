"""Testy Domain_Collections/helpers.py::get_user_id (bez databáze)."""

import types
import uuid

import pytest

from src.ServiceDefinitions.BaseService import ServiceExceptionWithCode
from src.ServiceDefinitions.Domain_Collections import errors
from src.ServiceDefinitions.Domain_Collections.helpers import get_user_id
from tests.diagnostics_collections.support import assert_service_error

USER_ID = uuid.UUID("11111111-2222-4333-8444-555555555555")


def ctx(user):
    return types.SimpleNamespace(user=user)


def test_helpers__get_user_id__dict_with_str_id():
    assert get_user_id(ctx({"id": str(USER_ID)})) == USER_ID


def test_helpers__get_user_id__dict_with_uuid_id():
    assert get_user_id(ctx({"id": USER_ID})) == USER_ID


def test_helpers__get_user_id__object_with_str_id():
    assert get_user_id(ctx(types.SimpleNamespace(id=str(USER_ID)))) == USER_ID


def test_helpers__get_user_id__object_with_uuid_id():
    assert get_user_id(ctx(types.SimpleNamespace(id=USER_ID))) == USER_ID


def test_helpers__get_user_id__always_returns_uuid_instance():
    assert isinstance(get_user_id(ctx({"id": str(USER_ID)})), uuid.UUID)


@pytest.mark.parametrize(
    "user",
    [None, {}, {"id": None}, types.SimpleNamespace(), types.SimpleNamespace(id=None)],
    ids=["none", "empty_dict", "dict_id_none", "object_without_id", "object_id_none"],
)
def test_helpers__get_user_id__missing_user_raises_not_authenticated(user):
    with pytest.raises(ServiceExceptionWithCode) as exc_info:
        get_user_id(ctx(user))
    assert exc_info.value.code == errors.NOT_AUTHENTICATED
    assert exc_info.value.location == "get_user_id"


@pytest.mark.asyncio
async def test_helpers__get_user_id__empty_string_id_is_not_authenticated():
    """Prázdný řetězec je 'žádné id'. Očekává se NOT_AUTHENTICATED, ne ValueError z uuid.UUID('')."""

    async def call():
        return get_user_id(ctx({"id": ""}))

    await assert_service_error(errors.NOT_AUTHENTICATED, call(), "get_user_id(id='')")


@pytest.mark.asyncio
async def test_helpers__get_user_id__invalid_uuid_string_is_service_error():
    """Neplatný UUID řetězec by měl skončit kódovanou chybou, ne surovým ValueError."""

    async def call():
        return get_user_id(ctx({"id": "tohle-neni-uuid"}))

    exc = await assert_service_error(errors.NOT_AUTHENTICATED, call(), "get_user_id(id='tohle-neni-uuid')")
    assert exc is not None