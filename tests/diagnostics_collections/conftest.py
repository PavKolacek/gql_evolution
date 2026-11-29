"""Fixtures a souhrnný výpis pro diagnostické testy Collections.

Samostatná SQLite DB v paměti pro každý test (stejný princip jako tag_ctx v tests/services/conftest.py).
"""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.Dataloaders import LoaderMap
from src.DBDefinitions import BaseDBModel
from src.ServiceDefinitions.ServiceContext import ServiceContext
from tests.diagnostics_collections.support import OTHER_ID, OWNER_ID, as_user, make_collection, make_type


@pytest_asyncio.fixture
async def coll_ctx():
    """ServiceContext nad prázdnou DB; přihlášený je OWNER_ID."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(BaseDBModel.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield ServiceContext(
            loaders=LoaderMap(session),
            user={"id": str(OWNER_ID)},
            session=session,
        )

    await engine.dispose()


@pytest.fixture
def other_ctx(coll_ctx):
    """Stejná DB a session, ale přihlášený je jiný uživatel (OTHER_ID)."""
    return as_user(coll_ctx, OTHER_ID)


@pytest.fixture
def anon_ctx(coll_ctx):
    """Stejná DB a session, ale nepřihlášený uživatel."""
    return as_user(coll_ctx, None)


@pytest_asyncio.fixture
async def etype(coll_ctx):
    """Jeden typ entity (např. Projekt)."""
    return await make_type(coll_ctx, "Projekt")


@pytest_asyncio.fixture
async def coll(coll_ctx):
    """Kolekce patřící OWNER_ID."""
    return await make_collection(coll_ctx, "Oblíbené")


# --------------------------------------------------------------------------- souhrn
def pytest_terminal_summary(terminalreporter):
    """Na konci vypíše, které funkce služeb fungují a které ne.

    Jména testů mají tvar test_<Služba>__<Funkce>__<scénář>.
    """
    seen = {}
    for outcome in ("passed", "failed", "error"):
        for report in terminalreporter.stats.get(outcome, []):
            nodeid = report.nodeid.replace("\\", "/")
            if "diagnostics_collections" not in nodeid:
                continue
            base = nodeid.split("::")[-1].split("[")[0]
            parts = base.split("__", 2)
            if len(parts) < 3:
                continue
            seen[nodeid] = (parts[0].removeprefix("test_"), parts[1], parts[2], outcome == "passed")

    if not seen:
        return

    groups = {}
    for service, function, scenario, ok in seen.values():
        groups.setdefault((service, function), []).append((scenario, ok))

    terminalreporter.write_sep("=", "Collections - přehled funkcí")
    for (service, function), rows in sorted(groups.items()):
        failed = [scenario for scenario, ok in rows if not ok]
        status = "OK     " if not failed else "SELHÁVÁ"
        terminalreporter.write_line(
            f"{status}  {service}.{function}  ({len(rows) - len(failed)}/{len(rows)})"
        )
        for scenario in failed:
            terminalreporter.write_line(f"             - {scenario}")