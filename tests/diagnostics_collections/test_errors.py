"""Testy slovníku chybových kódů Domain_Collections/errors.py."""

import pathlib
import uuid

import pytest

from src.ServiceDefinitions.Domain_Collections import errors
from src.ServiceDefinitions.Domain_Tags import ErrorCodes as tag_errors

CODES = {
    name: value
    for name, value in vars(errors).items()
    if name.isupper() and name != "ERROR_CODES" and isinstance(value, str)
}
SERVICE_DIR = pathlib.Path(errors.__file__).parent


def _service_source() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in SERVICE_DIR.glob("*.py")
        if path.name not in {"errors.py", "__init__.py"}
    )


def test_errors__constants__module_defines_codes():
    assert CODES, "errors.py neobsahuje žádné kódy"


@pytest.mark.parametrize("name", sorted(CODES))
def test_errors__constants__is_canonical_lowercase_uuid(name):
    value = CODES[name]
    assert str(uuid.UUID(value)) == value, f"{name}={value!r} není UUID v kanonickém tvaru (malá písmena)"


def test_errors__constants__values_are_unique():
    values = list(CODES.values())
    duplicates = {v for v in values if values.count(v) > 1}
    assert not duplicates, f"Duplicitní kódy: {duplicates}"


def test_errors__ERROR_CODES__is_dict_of_str_to_str():
    assert isinstance(errors.ERROR_CODES, dict)
    assert all(isinstance(k, str) and isinstance(v, str) for k, v in errors.ERROR_CODES.items())


def test_errors__ERROR_CODES__keys_match_constants_exactly():
    assert set(errors.ERROR_CODES) == set(CODES.values()), (
        f"Chybí v ERROR_CODES: {set(CODES.values()) - set(errors.ERROR_CODES)}; "
        f"navíc v ERROR_CODES: {set(errors.ERROR_CODES) - set(CODES.values())}"
    )


@pytest.mark.parametrize("code", sorted(errors.ERROR_CODES))
def test_errors__ERROR_CODES__description_is_not_empty(code):
    assert errors.ERROR_CODES[code].strip(), f"Kód {code} nemá popis"


@pytest.mark.parametrize("name", sorted(CODES))
def test_errors__usage__code_is_raised_somewhere_in_services(name):
    assert f"errors.{name}" in _service_source(), (
        f"Kód {name} je definován, ale žádná služba ho nepoužívá (mrtvý kód, nebo chybí kontrola)"
    )


def test_errors__constants__do_not_collide_with_tag_domain_codes():
    tag_codes = {v for k, v in vars(tag_errors).items() if k.startswith("TAG_") and isinstance(v, str)}
    assert not (tag_codes & set(CODES.values())), "Kódy Collections se kryjí s kódy Tags"