"""Интеграция БД: админ, пул, участник, доступ (отдельный SQLite-файл, без app.database)."""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base, Participant, Pool
from app.services.access import is_admin, is_allowed_user
from app.services.importer import ImportedParticipantRow
from app.services.pools import add_or_update_participants, create_pool, delete_pool, upsert_admin


@pytest.mark.asyncio
async def test_admin_pool_participant_flow(tmp_path) -> None:
    db_path = tmp_path / "flow.db"
    url = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    engine = create_async_engine(url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with factory() as session:
        await upsert_admin(session, telegram_id=1001, username="chief", is_superuser=True)
        assert await is_admin(session, 1001, "chief") is True

        pool = await create_pool(session, name="FlowPool", daily_yield_percent=Decimal("2.0"))
        rows = [
            ImportedParticipantRow(
                telegram_id=42,
                telegram_username="u42",
                contribution_amount=Decimal("100"),
                transfer_amount=Decimal("10"),
                payout_per_day=Decimal("2"),
                total_user_contributions=Decimal("1000"),
                total_transfer_amount=Decimal("100"),
            )
        ]
        imported, _ = await add_or_update_participants(session, pool, rows)
        assert imported >= 1
        assert await is_allowed_user(session, 42, "u42") is True

        res = await session.execute(
            select(Participant).where(Participant.pool_id == pool.id, Participant.telegram_id == 42)
        )
        p = res.scalar_one()
        assert p.payout_per_day > 0

        pid = pool.id
        assert await delete_pool(session, pid) is True
        assert await session.get(Pool, pid) is None

    await engine.dispose()
