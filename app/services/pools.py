from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AdminAccess, Participant, Pool
from app.services.calculator import calculate_balance, calculate_participant_daily_payout
from app.services.importer import ImportedParticipantRow


async def create_pool(session: AsyncSession, name: str, daily_yield_percent: Decimal, description: str | None = None) -> Pool:
    pool = Pool(name=name.strip(), daily_yield_percent=daily_yield_percent, description=description)
    session.add(pool)
    await session.commit()
    await session.refresh(pool)
    return pool


async def list_pools(session: AsyncSession) -> list[Pool]:
    result = await session.execute(select(Pool).order_by(Pool.is_active.desc(), Pool.created_at.desc()))
    return list(result.scalars().all())


async def get_pool(session: AsyncSession, pool_id: int) -> Pool | None:
    return await session.get(Pool, pool_id)


async def delete_pool(session: AsyncSession, pool_id: int) -> bool:
    pool = await session.get(Pool, pool_id)
    if pool is None:
        return False
    await session.delete(pool)
    await session.commit()
    return True


async def update_pool_yield(session: AsyncSession, pool_id: int, daily_yield_percent: Decimal) -> Pool:
    pool = await session.get(Pool, pool_id)
    if pool is None:
        raise ValueError(f"Pool {pool_id} not found")
    pool.daily_yield_percent = daily_yield_percent
    await session.commit()
    await session.refresh(pool)
    return pool


async def upsert_admin(session: AsyncSession, telegram_id: int, username: str | None = None, is_superuser: bool = False) -> AdminAccess:
    result = await session.execute(select(AdminAccess).where(AdminAccess.telegram_id == telegram_id))
    existing = result.scalar_one_or_none()
    if existing is not None:
        existing.telegram_username = username
        existing.is_superuser = is_superuser
        existing.is_active = True
    else:
        session.add(
            AdminAccess(telegram_id=telegram_id, telegram_username=username, is_superuser=is_superuser, is_active=True)
        )
    await session.commit()
    result = await session.execute(select(AdminAccess).where(AdminAccess.telegram_id == telegram_id))
    return result.scalar_one()


async def delete_participant(session: AsyncSession, pool_id: int, telegram_id: int) -> None:
    await session.execute(delete(Participant).where(Participant.pool_id == pool_id, Participant.telegram_id == telegram_id))
    await session.commit()


async def list_participants(session: AsyncSession, pool_id: int) -> list[Participant]:
    result = await session.execute(select(Participant).where(Participant.pool_id == pool_id).order_by(Participant.telegram_username.asc().nulls_last()))
    return list(result.scalars().all())


async def add_or_update_participants(
    session: AsyncSession,
    pool: Pool,
    rows: Sequence[ImportedParticipantRow],
) -> tuple[int, int]:
    imported = 0
    skipped = 0
    total_contributions = sum((Decimal(row.contribution_amount) for row in rows), Decimal("0"))
    total_transfer_amount = sum((Decimal(row.transfer_amount) for row in rows), Decimal("0"))

    for row in rows:
        participant_result = await session.execute(
            select(Participant).where(Participant.pool_id == pool.id, Participant.telegram_id == row.telegram_id)
        )
        participant = participant_result.scalar_one_or_none()
        payout = calculate_participant_daily_payout(row.contribution_amount, total_contributions, pool.daily_yield_percent)
        balance = calculate_balance(row.contribution_amount, payout)
        if participant is None:
            participant = Participant(
                pool_id=pool.id,
                telegram_id=row.telegram_id,
                telegram_username=row.telegram_username,
                contribution_amount=row.contribution_amount,
                transfer_amount=row.transfer_amount,
                payout_per_day=payout,
                total_user_contributions=total_contributions,
                total_transfer_amount=total_transfer_amount,
                balance=balance,
                is_active=True,
            )
            session.add(participant)
            imported += 1
        else:
            participant.telegram_username = row.telegram_username
            participant.contribution_amount = row.contribution_amount
            participant.transfer_amount = row.transfer_amount
            participant.payout_per_day = payout
            participant.total_user_contributions = total_contributions
            participant.total_transfer_amount = total_transfer_amount
            participant.balance = balance
            participant.is_active = True
            imported += 1

    await session.commit()
    return imported, skipped


async def sync_allowlist_from_participants(session: AsyncSession, pool: Pool) -> int:
    result = await session.execute(select(Participant.telegram_id, Participant.telegram_username).where(Participant.pool_id == pool.id))
    rows = result.all()
    count = 0
    for telegram_id, telegram_username in rows:
        await upsert_admin(session, telegram_id=telegram_id, username=telegram_username, is_superuser=False)
        count += 1
    return count
