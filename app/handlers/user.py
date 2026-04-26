from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, User
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.formatting import cabinet_identity_match_values, participant_short_label
from app.models import Participant
from app.services.access import is_allowed_user

router = Router()


async def send_user_cabinet(
    message: Message,
    session: AsyncSession,
    *,
    for_user: User | None = None,
    heading: str = "💼 Ваши pools:",
) -> None:
    u = for_user if for_user is not None else message.from_user
    if u is None:
        return

    allowed = await is_allowed_user(session, u.id, u.username)
    if not allowed:
        await message.answer("Доступ к боту ограничен.", parse_mode=None)
        return

    uid = u.id
    name_conds = [
        func.lower(Participant.telegram_username) == func.lower(piece)
        for piece in cabinet_identity_match_values(u)
        if piece
    ]
    match_clause = or_(Participant.telegram_id == uid, *name_conds) if name_conds else (Participant.telegram_id == uid)

    result = await session.execute(
        select(Participant)
        .options(selectinload(Participant.pool))
        .where(Participant.is_active.is_(True), match_clause)
    )
    participants = result.scalars().all()

    if not participants:
        await message.answer("Данных по вашим pool не найдено.", parse_mode=None)
        return

    lines = [heading]
    for participant in participants:
        pool_title = participant.pool.name if participant.pool else str(participant.pool_id)
        who = participant_short_label(participant)
        lines.append(
            f"• 💼 «{pool_title}»\n"
            f"  🆔 id {participant.pool_id}\n"
            f"  👤 {who} - 💰 вклад {participant.contribution_amount}, "
            f"баланс {participant.balance}, выплата/день {participant.payout_per_day}"
        )
    await message.answer("\n".join(lines), parse_mode=None)


@router.message(Command("cabinet"))
async def cabinet(message: Message, session: AsyncSession) -> None:
    await send_user_cabinet(message, session)
