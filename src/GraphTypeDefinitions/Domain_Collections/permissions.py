"""Oprávnění domény Collections.

ENTITY_TYPE_ADMIN_ROLES:
    Role smějící spravovat číselník typů entit (globální data, bez rodičovského objektu).
    TODO (doménové rozhodnutí): název role nemá v repozitáři precedens; použita obecná role
    UOIS „administrátor“ (stejně jako Tags). Po potvrzení stačí upravit tento seznam.

OnlyForOwner:
    Atributová permission. Kolekce a jejich položky jsou soukromé; hodnotu atributu vidí jen vlastník.
    Rozhodnutí „je to vlastník?“ dělá service (CollectionService.IsOwner), zde se jen volá.
"""
import typing

from strawberry.permission import BasePermission

ENTITY_TYPE_ADMIN_ROLES = ['administrátor']


class OnlyForOwner(BasePermission):
    message = 'Only the owner of the collection (or its item) can read this attribute'

    def has_permission(self, source: typing.Any, info: typing.Any, **kwargs) -> bool:
        owner_id = source.get_db_value('owner_id') if source is not None else None
        service_ctx = info.ServiceCtx
        return service_ctx.Services.CollectionService.IsOwner(service_ctx, owner_id)