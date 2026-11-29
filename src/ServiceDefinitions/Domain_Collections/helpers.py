import typing
import uuid

from sqlalchemy import select

from src.ServiceDefinitions.BaseService import ServiceExceptionWithCode
from . import errors


def get_user_id(ctx) -> uuid.UUID:
    """Vrátí id přihlášeného uživatele jako UUID (podporuje dict i objekt).

    Chybějící, prázdné nebo nevalidní id znamená nepřihlášeného uživatele
    (NOT_AUTHENTICATED); surová ValueError z uuid.UUID se nikdy nepropustí.
    """
    user = ctx.user
    user_id = user.get("id") if isinstance(user, dict) else getattr(user, "id", None)
    if not user_id:
        raise ServiceExceptionWithCode(
            "User is not authenticated", code=errors.NOT_AUTHENTICATED, location="get_user_id"
        )
    if isinstance(user_id, uuid.UUID):
        return user_id
    try:
        return uuid.UUID(str(user_id))
    except ValueError:
        raise ServiceExceptionWithCode(
            "User id is not a valid UUID", code=errors.NOT_AUTHENTICATED, location="get_user_id"
        ) from None


async def select_by(ctx, loader, **filters) -> list[typing.Any]:
    """Vrátí vždy čerstvý list řádků odpovídajících filtru.

    loader.filter_by vrací generátor (je vždy pravdivý, nelze na něm volat len())
    a s jedním klíčem cachuje výsledek, takže po vložení/smazání vrací zastaralá data.
    Stejný princip jako BaseTagService.SelectBy v doméně Tags.
    """
    model = loader.getModel()
    statement = (
        select(model)
        .filter_by(**filters)
        .execution_options(populate_existing=True)
    )
    return list((await ctx.session.execute(statement)).scalars().all())