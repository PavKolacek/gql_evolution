import uuid

from src.ServiceDefinitions.Domain_Collections import errors


def test_every_error_code_is_unique_uuid_with_description():
    constants = {
        name: value
        for name, value in vars(errors).items()
        if name.isupper() and name != 'ERROR_CODES'
    }

    assert constants
    assert len(set(constants.values())) == len(constants)
    assert set(constants.values()) == set(errors.ERROR_CODES)
    for code, description in errors.ERROR_CODES.items():
        assert str(uuid.UUID(code)) == code
        assert description.strip()