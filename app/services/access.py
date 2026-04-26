from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AdminAccess, Participant


async def is_admin(session: AsyncSession, telegram_id: int, username: str | None = None) -> bool:
    statement = select(AdminAccess).where(AdminAccess.telegram_id == telegram_id, AdminAccess.is_active.is_(True))
    result = await session.execute(statement)
    admin = result.scalar_one_or_none()
    if admin:
        return True

    if username:
        statement = select(AdminAccess).where(AdminAccess.telegram_username == username, AdminAccess.is_active.is_(True))
        result = await session.execute(statement)
        return result.scalar_one_or_none() is not None

    return False


async def is_allowed_user(session: AsyncSession, telegram_id: int, username: str | None = None) -> bool:
    if await is_admin(session, telegram_id, username):
        return True

    statement = select(Participant.id).where(Participant.telegram_id == telegram_id, Participant.is_active.is_(True))
    result = await session.execute(statement)
    if result.first():
        return True

    if username:
        statement = select(Participant.id).where(Participant.telegram_username == username, Participant.is_active.is_(True))
        result = await session.execute(statement)
        return result.first() is not None

    return False
