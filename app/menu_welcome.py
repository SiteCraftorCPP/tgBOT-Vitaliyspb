"""Текст приветствия и списка pool для /start и обновления меню."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.formatting import format_pool_list_block
from app.models import AdminAccess, Pool


async def build_welcome_bundle(session: AsyncSession, telegram_id: int) -> tuple[str, bool]:
    admin_result = await session.execute(
        select(AdminAccess.id).where(AdminAccess.telegram_id == telegram_id, AdminAccess.is_active.is_(True))
    )
    is_admin = admin_result.first() is not None
    result = await session.execute(select(Pool).order_by(Pool.created_at.desc()))
    pools = result.scalars().all()
    pool_list = "\n\n".join(format_pool_list_block(p) for p in pools) if pools else "Пока нет pool."
    text = f"✅ Доступ есть.\n\n📋 Ваши pool:\n\n{pool_list}"
    return text, is_admin
