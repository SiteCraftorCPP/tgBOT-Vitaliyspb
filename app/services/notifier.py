from __future__ import annotations

import logging
from decimal import Decimal
from typing import NamedTuple

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.formatting import format_yield_percent, participant_short_label
from app.models import BroadcastLog, Participant, Pool
from app.services.calculator import (
    calculate_balance,
    calculate_participant_daily_payout,
    calculate_percent_of_contribution,
)

logger = logging.getLogger(__name__)


class BroadcastResult(NamedTuple):
    log: BroadcastLog
    attempted: int


def broadcast_finish_message(result: BroadcastResult) -> str:
    if result.attempted == 0:
        return "Нет активных участников для рассылки."
    return "Рассылка завершена."


def build_broadcast_preview(pool: Pool, sample: Participant, *, recipients_count: int) -> str:
    body = build_participant_broadcast_message(pool, sample)
    label = participant_short_label(sample)
    return (
        "📨 Предпросмотр рассылки\n\n"
        f"Каждому из {recipients_count} участников уходит своё сообщение: свои вклад, выплата и баланс "
        f"(пересчёт по текущей доходности). Общие для всех — только название pool и доходность.\n\n"
        f"Пример текста для одного участника ({label}, 🆔 {sample.telegram_id}):\n\n"
        f"{body}"
    )


def build_participant_broadcast_message(pool: Pool, participant: Participant) -> str:
    """Текст рассылки строго по данным и доле этого участника в pool (не общий доход pool)."""
    contribution = Decimal(participant.contribution_amount)
    pool_total_contrib = Decimal(participant.total_user_contributions)
    personal_payout = calculate_participant_daily_payout(
        contribution,
        pool_total_contrib,
        pool.daily_yield_percent,
    )
    percent = calculate_percent_of_contribution(contribution, personal_payout)
    balance_line = calculate_balance(contribution, personal_payout)
    y = format_yield_percent(pool.daily_yield_percent)
    return (
        f"💼 Pool: {pool.name}\n"
        f"📈 Доходность: {y}%\n"
        f"💰 Ваш вклад: {contribution}\n"
        f"💸 Ваша выплата за день: {personal_payout}\n"
        f"📎 Выплата от вклада: {percent}%\n"
        f"💼 Текущий баланс: {balance_line}"
    )


async def broadcast_pool_update(bot: Bot, session: AsyncSession, pool_id: int) -> BroadcastResult:
    pool = await session.get(Pool, pool_id)
    if pool is None:
        raise ValueError(f"Pool {pool_id} not found")

    participants = await session.execute(
        select(Participant).where(Participant.pool_id == pool_id, Participant.is_active.is_(True))
    )
    participants_list = participants.scalars().all()
    attempted = len(participants_list)

    sent_to = 0
    for participant in participants_list:
        message = build_participant_broadcast_message(pool, participant)
        try:
            await bot.send_message(participant.telegram_id, message)
            sent_to += 1
        except TelegramBadRequest as exc:
            logger.warning(
                "Рассылка: не отправлено telegram_id=%s username=%s pool_id=%s: %s",
                participant.telegram_id,
                participant.telegram_username,
                pool_id,
                exc,
            )
        except Exception:
            logger.exception(
                "Рассылка: ошибка отправки telegram_id=%s username=%s pool_id=%s",
                participant.telegram_id,
                participant.telegram_username,
                pool_id,
            )

    log = BroadcastLog(
        pool_id=pool_id,
        message=f"Broadcast for pool {pool.name}",
        sent_to=sent_to,
        status="sent",
    )
    session.add(log)
    await session.commit()
    return BroadcastResult(log=log, attempted=attempted)
