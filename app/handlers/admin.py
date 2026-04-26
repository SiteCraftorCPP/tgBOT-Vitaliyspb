from __future__ import annotations

from decimal import Decimal, InvalidOperation

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.formatting import format_pool_list_block, format_yield_percent, participant_short_label
from app.fsm_states import ImportExcelStates
from app.keyboards import fsm_back_inline
from app.models import Participant, Pool
from app.services.access import is_admin
from app.services.calculator import calculate_balance, calculate_participant_daily_payout, calculate_pool_daily_profit
from app.services.notifier import broadcast_finish_message, broadcast_pool_update
from app.services.pool_import import import_participants_file
from app.services.pools import (
    create_pool,
    delete_participant,
    delete_pool,
    list_participants,
    list_pools,
    update_pool_yield,
)

router = Router()


def _split_args(text: str, expected: int) -> list[str]:
    parts = text.split(maxsplit=expected)
    return parts[1:] if len(parts) > 1 else []


async def _ensure_admin(message: Message, session: AsyncSession) -> bool:
    allowed = await is_admin(session, message.from_user.id, message.from_user.username)
    if not allowed:
        await message.answer("Команда доступна только администраторам.")
        return False
    return True


@router.message(Command("pools"))
async def cmd_pools(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    pools = await list_pools(session)
    if not pools:
        await message.answer("Пулов пока нет.")
        return
    lines = [format_pool_list_block(pool) for pool in pools]
    await message.answer("\n\n".join(lines), parse_mode=None)


@router.message(Command("add_pool"))
async def cmd_add_pool(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 100)
    if len(args) < 1:
        await message.answer(
            "Использование: /add_pool <название> [доходность_%] [описание]\n"
            "Без доходности создаётся с 0%.",
            parse_mode=None,
        )
        return
    name = args[0]
    description: str | None
    if len(args) == 1:
        daily_yield_percent = Decimal("0")
        description = None
    elif len(args) == 2:
        try:
            daily_yield_percent = Decimal(args[1].replace(",", "."))
            description = None
        except InvalidOperation:
            daily_yield_percent = Decimal("0")
            description = args[1]
    else:
        try:
            daily_yield_percent = Decimal(args[1].replace(",", "."))
        except InvalidOperation:
            await message.answer("Некорректная доходность во втором аргументе.", parse_mode=None)
            return
        description = " ".join(args[2:]).strip() or None
    pool = await create_pool(session, name=name, daily_yield_percent=daily_yield_percent, description=description)
    await message.answer(f"Пул создан: {pool.id}. {pool.name}", parse_mode=None)


@router.message(Command("update_yield"))
async def cmd_update_yield(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 2)
    if len(args) != 2:
        await message.answer("Использование: /update_yield <pool_id> <daily_yield_percent>")
        return
    try:
        pool_id = int(args[0])
        daily_yield_percent = Decimal(args[1])
    except (ValueError, InvalidOperation):
        await message.answer("Неверные аргументы.")
        return
    pool = await update_pool_yield(session, pool_id, daily_yield_percent)
    await message.answer(
        f"Доходность пула {pool.name} обновлена до {format_yield_percent(pool.daily_yield_percent)}%.",
        parse_mode=None,
    )


@router.message(Command("add_member"))
async def cmd_add_member(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 6)
    if len(args) < 6:
        await message.answer(
            "Использование: /add_member <pool_id> <telegram_id> <username> <contribution> <transfer> <payout>"
        )
        return
    try:
        pool_id = int(args[0])
        telegram_id = int(args[1])
        username = args[2] if args[2] != "-" else None
        contribution = Decimal(args[3])
        transfer = Decimal(args[4])
        payout = Decimal(args[5])
    except (ValueError, InvalidOperation):
        await message.answer("Неверные аргументы.")
        return
    pool = await session.get(Pool, pool_id)
    if pool is None:
        await message.answer("Пул не найден.")
        return
    participant = Participant(
        pool_id=pool.id,
        telegram_id=telegram_id,
        telegram_username=username,
        contribution_amount=contribution,
        transfer_amount=transfer,
        payout_per_day=payout,
        total_user_contributions=contribution,
        total_transfer_amount=transfer,
        balance=calculate_balance(contribution, payout),
        is_active=True,
    )
    session.add(participant)
    await session.commit()
    await message.answer(f"Участник добавлен в пул {pool.name}.")


@router.message(Command("delete_member"))
async def cmd_delete_member(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 2)
    if len(args) != 2:
        await message.answer("Использование: /delete_member <pool_id> <telegram_id>")
        return
    try:
        pool_id = int(args[0])
        telegram_id = int(args[1])
    except ValueError:
        await message.answer("Неверные аргументы.")
        return
    await delete_participant(session, pool_id=pool_id, telegram_id=telegram_id)
    await message.answer("Участник удалён.")


@router.message(Command("delete_pool"))
async def cmd_delete_pool(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 1)
    if len(args) != 1:
        await message.answer("Использование: /delete_pool <pool_id>", parse_mode=None)
        return
    try:
        pool_id = int(args[0])
    except ValueError:
        await message.answer("Неверный pool_id.", parse_mode=None)
        return
    if not await delete_pool(session, pool_id):
        await message.answer("Пул не найден.", parse_mode=None)
        return
    await message.answer(f"🗑 Pool id {pool_id} удалён.", parse_mode=None)


@router.message(Command("stats"))
async def cmd_stats(message: Message, session: AsyncSession) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 1)
    if not args:
        await message.answer("Использование: /stats <pool_id>")
        return
    try:
        pool_id = int(args[0])
    except ValueError:
        await message.answer("Неверный pool_id.")
        return
    pool = await session.get(Pool, pool_id)
    if pool is None:
        await message.answer("Пул не найден.")
        return
    participants = await list_participants(session, pool_id)
    total_contributions = sum((p.contribution_amount for p in participants), Decimal("0"))
    total_profit = calculate_pool_daily_profit(total_contributions, pool.daily_yield_percent)
    lines = [
        f"💼 Pool: {pool.name}",
        f"📈 Доходность: {format_yield_percent(pool.daily_yield_percent)}%",
        f"👥 Участников: {len(participants)}",
        f"💰 Сумма вкладов: {total_contributions}",
        f"📊 Доход pool за день: {total_profit}",
    ]
    for participant in participants:
        who = participant_short_label(participant)
        lines.append(
            f"• 👤 {who}: 🆔 {participant.telegram_id}, вклад {participant.contribution_amount}"
        )
    await message.answer("\n".join(lines), parse_mode=None)


@router.message(Command("import"))
async def cmd_import(message: Message, session: AsyncSession, state: FSMContext) -> None:
    if not await _ensure_admin(message, session):
        return
    await state.set_state(ImportExcelStates.waiting_file)
    await state.update_data(import_target_pool_id=None)
    await message.answer(
        "Пришлите файл .xlsx или .numbers:",
        parse_mode=None,
        reply_markup=fsm_back_inline(),
    )


@router.message(
    F.document,
    ~StateFilter(ImportExcelStates.waiting_file),
    ~StateFilter(ImportExcelStates.waiting_pool_id),
)
async def document_upload(message: Message, session: AsyncSession, bot) -> None:
    if not await _ensure_admin(message, session):
        return
    if message.caption is None or not message.caption.strip().lower().startswith("pool:"):
        await message.answer(
            "Откройте импорт через меню или командой /import.\n"
            "Либо подпишите файл, например: pool:5",
            parse_mode=None,
        )
        return
    try:
        pool_id = int(message.caption.split(":", 1)[1].strip())
    except ValueError:
        await message.answer("В подписи нужен номер pool, например pool:5.", parse_mode=None)
        return
    pool = await session.get(Pool, pool_id)
    if pool is None:
        await message.answer("Пул не найден.")
        return
    file_info = await bot.get_file(message.document.file_id)
    destination = f"uploads_{message.document.file_id}_{message.document.file_name or 'file'}"
    await bot.download_file(file_info.file_path, destination)
    try:
        imported, skipped = await import_participants_file(
            session, pool, destination, message.document.file_name or "file"
        )
    except (OSError, ValueError) as exc:
        await message.answer("Ошибка импорта.", parse_mode=None)
        return
    await message.answer(
        f"✅ Импорт завершён: {imported} строк, пропущено: {skipped}.",
        parse_mode=None,
    )


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, session: AsyncSession, bot) -> None:
    if not await _ensure_admin(message, session):
        return
    args = _split_args(message.text, 1)
    if not args:
        await message.answer("Использование: /broadcast <pool_id>")
        return
    try:
        pool_id = int(args[0])
    except ValueError:
        await message.answer("Неверный pool_id.")
        return
    result = await broadcast_pool_update(bot, session, pool_id)
    await message.answer(broadcast_finish_message(result), parse_mode=None)
