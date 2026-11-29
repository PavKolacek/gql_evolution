from uoishelpers.dataloaders.IDLoader import IDLoader

from src.DBDefinitions import CollectionModel
from src.ServiceDefinitions.BaseService import BaseService, ServiceExceptionWithCode
from src.ServiceDefinitions.ServiceContext import ServiceContext
from . import errors
from .helpers import get_user_id, select_by


class CollectionService(BaseService[IDLoader[CollectionModel]]):
    @classmethod
    async def getLoader(cls, ctx: ServiceContext) -> IDLoader[CollectionModel]:
        return ctx.loaders.CollectionModel

    @classmethod
    async def EnsureOwner(cls, ctx, collection_id) -> CollectionModel:
        """Načte kolekci a ověří, že patří přihlášenému uživateli."""
        # nejdřív přihlášení, ať nepřihlášený nezjistí, zda kolekce existuje
        user_id = get_user_id(ctx)
        # loader.load(None) vyhazuje TypeError, proto None zachytíme dřív
        collection = None if collection_id is None else await cls.ReadById(ctx, collection_id)
        if collection is None:
            raise ServiceExceptionWithCode(
                "Collection not found", code=errors.COLLECTION_NOT_FOUND, location="EnsureOwner"
            )
        if collection.owner_id != user_id:
            raise ServiceExceptionWithCode(
                "You are not owner of the collection",
                code=errors.COLLECTION_NOT_OWNER,
                location="EnsureOwner",
            )
        return collection

    @classmethod
    async def CreateForUser(cls, ctx, entity):
        """Vlastníkem je vždy přihlášený uživatel, ne hodnota ze vstupu."""
        entity.owner_id = get_user_id(ctx)
        return await cls.Create(ctx, entity)

    @classmethod
    async def UpdateByOwner(cls, ctx, entity):
        """Update vlastníkem. Vlastník kolekce se tímto způsobem změnit nedá."""
        collection = await cls.EnsureOwner(ctx, entity.id)

        # owner_id ze vstupu nikdy nepřebíjí stávajícího vlastníka (dvojitá pojistka:
        # atribut na vstupu i extraValues)
        entity.owner_id = collection.owner_id
        result = await cls.Update(ctx, entity, extraValues={"owner_id": collection.owner_id})
        if result is None:
            raise ServiceExceptionWithCode(
                "Collection was changed by someone else",
                code=errors.COLLECTION_CONFLICT,
                location="UpdateByOwner",
            )
        return result

    @classmethod
    async def DeleteByOwner(cls, ctx, entity):
        collection = await cls.EnsureOwner(ctx, entity.id)

        # kontrola lastchange PŘED mazáním položek, ať se při konfliktu nic nesmaže
        lastchange = getattr(entity, "lastchange", None)
        if lastchange is not None and lastchange != collection.lastchange:
            raise ServiceExceptionWithCode(
                "Collection was changed by someone else",
                code=errors.COLLECTION_CONFLICT,
                location="DeleteByOwner",
            )

        # nejdřív položky (FK), potom kolekce
        await ctx.Services.CollectionItemService.DeleteAllInCollection(ctx, entity.id)
        return await cls.Delete(ctx, entity)

    @classmethod
    async def ReadMine(cls, ctx):
        loader = await cls.getLoader(ctx)
        return await select_by(ctx, loader, owner_id=get_user_id(ctx))