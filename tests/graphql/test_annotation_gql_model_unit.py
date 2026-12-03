from __future__ import annotations

import types
import uuid

import pytest
from uoishelpers.gqlpermissions.RbacInsertProviderExtension import (
    RbacInsertProviderExtension,
)

from src.GraphTypeDefinitions.Domain_Annotation.AnnotationGQLModel import (
    AnnotationMutation,
)


@pytest.mark.asyncio
async def test_annotation_insert_uses_owner_id_as_rbac_object_id():
    field = next(
        field
        for field in AnnotationMutation.__strawberry_definition__.fields
        if field.python_name == "annotation_insert"
    )
    extension = next(
        extension
        for extension in field.extensions
        if isinstance(extension, RbacInsertProviderExtension)
    )
    owner_id = uuid.uuid4()

    rbacobject_id = await extension.provide_rbac_object_id(
        None,
        types.SimpleNamespace(),
        annotation=types.SimpleNamespace(owner_id=owner_id),
    )

    assert extension.rbac_key_name == "owner_id"
    assert rbacobject_id == owner_id
