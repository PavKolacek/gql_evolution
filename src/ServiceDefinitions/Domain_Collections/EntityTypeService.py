from uoishelpers.dataloaders.IDLoader import IDLoader

from src.DBDefinitions import EntityTypeModel
from src.ServiceDefinitions.BaseService import BaseService, ServiceExceptionWithCode
from src.ServiceDefinitions.ServiceContext import ServiceContext
from . import errors
from .helpers import select_by


class EntityTypeService(BaseService[IDLoader[EntityTypeModel]]):
    @classmethod
    async def getLoader(cls, ctx: ServiceContext) -> IDLoader[EntityTypeModel]:
        return ctx.loaders.EntityTypeModel

    @classmethod
    async def EnsureExists(cls, ctx, type_id):
        # loader.load(None) vyhazuje TypeError, proto None zachytíme dřív
        entity_type = None if type_id is None else await cls.ReadById(ctx, type_id)
        if entity_type is None:
            raise ServiceExceptionWithCode(
                "Entity type not found", code=errors.ENTITY_TYPE_NOT_FOUND, location="EnsureExists"
            )
        return entity_type

    @classmethod
    async def GetChildren(cls, ctx, type_id):
        loader = await cls.getLoader(ctx)
        return await select_by(ctx, loader, parent_id=type_id)

    @classmethod
    async def EnsureNoCycle(cls, ctx, type_id, new_parent_id):
        """Jdeme od nového rodiče nahoru; narazíme-li na type_id, vznikl by cyklus.

        Nový rodič musí existovat (ENTITY_TYPE_NOT_FOUND). Přerušený řetěz výše
        ve stromu už jen ukončí průchod.
        """
        loader = await cls.getLoader(ctx)
        current = new_parent_id
        visited = set()
        is_new_parent = True
        while current is not None:
            if current == type_id or current in visited:
                raise ServiceExceptionWithCode(
                    "Parent change would create a cycle",
                    code=errors.ENTITY_TYPE_CYCLE,
                    location="EnsureNoCycle",
                )
            visited.add(current)
            row = await loader.load(current)
            if row is None:
                if is_new_parent:
                    raise ServiceExceptionWithCode(
                        "Parent entity type not found",
                        code=errors.ENTITY_TYPE_NOT_FOUND,
                        location="EnsureNoCycle",
                    )
                break
            is_new_parent = False
            current = getattr(row, "parent_id", None)

    @classmethod
    async def UpdateType(cls, ctx, entity):
        """Update typu: kontroluje existenci, cyklus při změně rodiče a zastaralý lastchange."""
        await cls.EnsureExists(ctx, entity.id)

        # Pravdivá hodnota = skutečný nový rodič. None (kořen), strawberry.UNSET
        # (pole nebylo ve vstupu) i chybějící atribut jsou nepravdivé a cyklus se neřeší.
        new_parent_id = getattr(entity, "parent_id", None)
        if new_parent_id:
            await cls.EnsureNoCycle(ctx, entity.id, new_parent_id)

        result = await cls.Update(ctx, entity)
        if result is None:
            raise ServiceExceptionWithCode(
                "Entity type was changed by someone else",
                code=errors.ENTITY_TYPE_CONFLICT,
                location="UpdateType",
            )
        return result

    @classmethod
    async def DeleteType(cls, ctx, entity):
        """Delete jen pokud typ existuje, nemá potomky a není použit v položkách."""
        row = await cls.EnsureExists(ctx, entity.id)

        lastchange = getattr(entity, "lastchange", None)
        if lastchange is not None and lastchange != row.lastchange:
            raise ServiceExceptionWithCode(
                "Entity type was changed by someone else",
                code=errors.ENTITY_TYPE_CONFLICT,
                location="DeleteType",
            )

        if await cls.GetChildren(ctx, entity.id):
            raise ServiceExceptionWithCode(
                "Entity type has children", code=errors.ENTITY_TYPE_IN_USE, location="DeleteType"
            )
        items = await select_by(ctx, ctx.loaders.CollectionItemModel, entity_type_id=entity.id)
        if items:
            raise ServiceExceptionWithCode(
                "Entity type is used by collection items",
                code=errors.ENTITY_TYPE_IN_USE,
                location="DeleteType",
            )
        return await cls.Delete(ctx, entity)