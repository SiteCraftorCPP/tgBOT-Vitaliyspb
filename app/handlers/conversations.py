"""Сценарии меню (инлайн) и FSM. Команды /add_pool и т.д. - в admin.py."""
from __future__ import annotations

import logging
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, User
from sqlalchemy.ext.asyncio import AsyncSession

from app.fsm_states import (
    AddMemberStates,
    AddPoolStates,
    DeleteMemberStates,
    ImportExcelStates,
    StatsStates,
    UpdateYieldStates,
)
from app.formatting import format_pools_section_text, format_pool_list_block, format_yield_percent, participant_short_label
from app.handlers.user import send_user_cabinet
from app.keyboards import (
    ACT_ADD_MEMBER,
    ACT_ADD_POOL,
    ACT_CABINET,
    ACT_DEL_MEMBER,
    ACT_STATS,
    BCCAN,
    FSM_BACK_CB,
    NAV_MAIN,
    NAV_PEOPLE,
    NAV_POOLS,
    broadcast_confirm_inline,
    fsm_back_inline,
    main_menu_inline,
    people_section_inline,
    pool_detail_keyboard,
    pools_nav_keyboard,
)
from app.models import Participant, Pool
from app.services.access import is_admin, is_allowed_user
from app.services.calculator import calculate_balance, calculate_pool_daily_profit
from app.services.notifier import broadcast_finish_message, broadcast_pool_update, build_broadcast_preview
from app.services.pool_import import import_participants_file, safe_unlink
from app.services.pools import (
    create_pool,
    delete_participant,
    delete_pool,
    list_participants,
    list_pools,
    update_pool_yield,
)

router = Router()

DEC_ZERO = Decimal("0")
logger = logging.getLogger(__name__)


async def _admin_only_message(message: Message, session: AsyncSession) -> bool:
    ok = await is_admin(session, message.from_user.id, message.from_user.username)
    if not ok:
        await message.answer("Это доступно только администраторам.", parse_mode=None)
    return ok


async def _admin_only_callback(callback: CallbackQuery, session: AsyncSession) -> bool:
    ok = await is_admin(session, callback.from_user.id, callback.from_user.username)
    if not ok:
        await callback.answer("Только для администраторов.", show_alert=True)
    return ok


async def _reply_main_menu(
    message: Message,
    session: AsyncSession,
    *,
    acting_user: User | None = None,
) -> None:
    """acting_user — кто нажал кнопку (для callback у message.from_user часто бот, и меню становится «не админским»)."""
    u = acting_user if acting_user is not None else message.from_user
    adm = bool(u and await is_admin(session, u.id, u.username))
    await message.answer(
        "Выберите раздел:",
        reply_markup=main_menu_inline(is_admin=adm),
        parse_mode=None,
    )


async def _safe_edit_nav(callback: CallbackQuery, *, text: str, reply_markup) -> None:
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup, parse_mode=None)
    except TelegramBadRequest:
        await callback.message.answer(text, reply_markup=reply_markup, parse_mode=None)


async def _refresh_pools_section(callback: CallbackQuery, session: AsyncSession) -> None:
    pools = await list_pools(session)
    text = format_pools_section_text(pools)
    kb = pools_nav_keyboard(pools)
    await _safe_edit_nav(callback, text=text, reply_markup=kb)


@router.message(Command("cancel"))
async def cancel_fsm(message: Message, state: FSMContext, session: AsyncSession) -> None:
    if await state.get_state() is None:
        await message.answer("Сценарий не активен.", parse_mode=None)
        return
    data = await state.get_data()
    safe_unlink(data.get("import_temp_path"))
    await state.clear()
    await message.answer("Отменено.", parse_mode=None)
    await _reply_main_menu(message, session)


@router.callback_query(F.data == FSM_BACK_CB)
async def fsm_back(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await callback.answer()
    current = await state.get_state()
    data = await state.get_data()
    msg = callback.message
    if current == ImportExcelStates.waiting_pool_id.state:
        safe_unlink(data.get("import_temp_path"))
        await state.clear()
        await state.set_state(ImportExcelStates.waiting_file)
        await msg.answer(
            "Пришлите файл .xlsx или .numbers:",
            parse_mode=None,
            reply_markup=fsm_back_inline(),
        )
        return
    if current == ImportExcelStates.waiting_file.state:
        await state.clear()
        await msg.answer("Импорт отменён.", parse_mode=None)
        await _reply_main_menu(msg, session, acting_user=callback.from_user)
        return
    safe_unlink(data.get("import_temp_path"))
    await state.clear()
    await msg.answer("Отменено.", parse_mode=None)
    await _reply_main_menu(msg, session, acting_user=callback.from_user)


# --- Навигация инлайн-меню ---
@router.callback_query(F.data == NAV_MAIN)
async def cb_nav_main(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    adm = await is_admin(session, callback.from_user.id, callback.from_user.username)
    await _safe_edit_nav(
        callback,
        text="Выберите раздел:",
        reply_markup=main_menu_inline(is_admin=adm),
    )


@router.callback_query(F.data == NAV_PEOPLE)
async def cb_nav_people(callback: CallbackQuery, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    await _safe_edit_nav(
        callback,
        text="👥 Участники pool - что сделать?",
        reply_markup=people_section_inline(),
    )


@router.callback_query(F.data == NAV_POOLS)
async def cb_nav_pools(callback: CallbackQuery, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    await _refresh_pools_section(callback, session)


@router.callback_query(F.data.startswith("poold:"))
async def cb_pool_detail(callback: CallbackQuery, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    try:
        pid = int(callback.data.partition(":")[2])
    except ValueError:
        await callback.answer("Ошибка.", show_alert=True)
        return
    pool = await session.get(Pool, pid)
    if pool is None:
        await callback.answer("Pool не найден.", show_alert=True)
        await _refresh_pools_section(callback, session)
        return
    await callback.answer()
    block = format_pool_list_block(pool)
    await _safe_edit_nav(
        callback,
        text=f"{block}\n\nВыберите действие:",
        reply_markup=pool_detail_keyboard(pool.id),
    )


@router.callback_query(F.data.startswith("bcsel:"))
async def cb_broadcast_pick_pool(callback: CallbackQuery, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    try:
        pid = int(callback.data.partition(":")[2])
    except ValueError:
        await callback.answer("Ошибка.", show_alert=True)
        return
    pool = await session.get(Pool, pid)
    if pool is None:
        await callback.answer("Pool не найден.", show_alert=True)
        return
    participants = await list_participants(session, pid)
    active = [p for p in participants if p.is_active]
    if not active:
        await callback.answer("Нет активных участников для рассылки.", show_alert=True)
        return
    preview = build_broadcast_preview(pool, active[0], recipients_count=len(active))
    await callback.answer()
    await callback.message.answer(
        preview,
        reply_markup=broadcast_confirm_inline(pid),
        parse_mode=None,
    )


@router.callback_query(F.data.startswith("bcsnd:"))
async def cb_broadcast_send(callback: CallbackQuery, session: AsyncSession, bot) -> None:
    if not await _admin_only_callback(callback, session):
        return
    try:
        pid = int(callback.data.partition(":")[2])
    except ValueError:
        await callback.answer("Ошибка.", show_alert=True)
        return
    if await session.get(Pool, pid) is None:
        await callback.answer("Pool не найден.", show_alert=True)
        return
    await callback.answer()
    try:
        result = await broadcast_pool_update(bot, session, pid)
    except Exception:
        logger.exception("Ошибка рассылки pool_id=%s", pid)
        try:
            await callback.message.edit_text("Ошибка рассылки.", reply_markup=None, parse_mode=None)
        except TelegramBadRequest:
            await callback.message.answer("Ошибка рассылки.", parse_mode=None)
        return
    text = broadcast_finish_message(result)
    try:
        await callback.message.edit_text(text, reply_markup=None, parse_mode=None)
    except TelegramBadRequest:
        await callback.message.answer(text, parse_mode=None)


@router.callback_query(F.data == BCCAN)
async def cb_broadcast_cancel(callback: CallbackQuery, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    try:
        await callback.message.edit_text("Рассылка отменена.", reply_markup=None, parse_mode=None)
    except TelegramBadRequest:
        await callback.message.answer("Рассылка отменена.", parse_mode=None)


@router.callback_query(F.data.startswith("pyld:"))
async def cb_pool_yield_shortcut(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    try:
        pid = int(callback.data.partition(":")[2])
    except ValueError:
        await callback.answer("Ошибка.", show_alert=True)
        return
    if await session.get(Pool, pid) is None:
        await callback.answer("Pool не найден.", show_alert=True)
        return
    await state.set_state(UpdateYieldStates.percent)
    await state.update_data(pool_id=pid)
    await callback.answer()
    await callback.message.answer(
        "Введите дневную доходность в процентах:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.callback_query(F.data.startswith("pimp:"))
async def cb_pool_import_shortcut(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    try:
        pid = int(callback.data.partition(":")[2])
    except ValueError:
        await callback.answer("Ошибка.", show_alert=True)
        return
    if await session.get(Pool, pid) is None:
        await callback.answer("Pool не найден.", show_alert=True)
        return
    await state.set_state(ImportExcelStates.waiting_file)
    await state.update_data(import_target_pool_id=pid)
    await callback.answer()
    await callback.message.answer(
        "Пришлите файл .xlsx или .numbers:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.callback_query(F.data.startswith("pdel:"))
async def cb_pool_delete_shortcut(callback: CallbackQuery, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    try:
        pid = int(callback.data.partition(":")[2])
    except ValueError:
        await callback.answer("Ошибка.", show_alert=True)
        return
    if not await delete_pool(session, pid):
        await callback.answer("Pool не найден.", show_alert=True)
    else:
        await callback.answer("Удалено.")
    await _refresh_pools_section(callback, session)


@router.callback_query(F.data == ACT_CABINET)
async def cb_cabinet(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    if not await is_allowed_user(session, callback.from_user.id, callback.from_user.username):
        await callback.message.answer("Доступ ограничен.", parse_mode=None)
        return
    await send_user_cabinet(callback.message, session, for_user=callback.from_user)


@router.callback_query(F.data == ACT_ADD_POOL)
async def cb_add_pool(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    await state.set_state(AddPoolStates.name)
    await callback.message.answer("Введите название pool:", reply_markup=fsm_back_inline(), parse_mode=None)


@router.callback_query(F.data == ACT_ADD_MEMBER)
async def cb_add_member(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    await state.set_state(AddMemberStates.pool_id)
    await callback.message.answer(
        "Введите номер pool:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.callback_query(F.data == ACT_DEL_MEMBER)
async def cb_del_member(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    await state.set_state(DeleteMemberStates.pool_id)
    await callback.message.answer("Введите номер pool:", reply_markup=fsm_back_inline(), parse_mode=None)


@router.callback_query(F.data == ACT_STATS)
async def cb_stats(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    if not await _admin_only_callback(callback, session):
        return
    await callback.answer()
    await state.set_state(StatsStates.pool_id)
    await callback.message.answer(
        "Введите номер pool:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


# --- FSM: добавить пул ---
@router.message(AddPoolStates.name)
async def add_pool_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not name:
        await message.answer("Название не может быть пустым.", parse_mode=None)
        return
    await state.update_data(name=name)
    await state.set_state(AddPoolStates.description)
    await message.answer(
        "Введите описание pool:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.message(AddPoolStates.description)
async def add_pool_desc(message: Message, state: FSMContext, session: AsyncSession) -> None:
    raw = (message.text or "").strip()
    desc = None if raw in ("", "-") else raw
    data = await state.get_data()
    await state.clear()
    pool = await create_pool(
        session,
        name=data["name"],
        daily_yield_percent=DEC_ZERO,
        description=desc,
    )
    await message.answer(
        f"✅ Pool «{pool.name}» создан.\n🆔 id {pool.id}\n"
        f"Доходность задайте в карточке pool (кнопка «Доходность»).\n"
        f"📈 сейчас: {format_yield_percent(pool.daily_yield_percent)}%",
        parse_mode=None,
    )
    await _reply_main_menu(message, session)


# --- FSM: участник ---
@router.message(AddMemberStates.pool_id)
async def add_member_pool(message: Message, state: FSMContext, session: AsyncSession) -> None:
    try:
        pool_id = int((message.text or "").strip())
    except ValueError:
        await message.answer("Нужен номер pool.", parse_mode=None)
        return
    if await session.get(Pool, pool_id) is None:
        await message.answer("Такого pool нет. Введите снова.", parse_mode=None)
        return
    await state.update_data(pool_id=pool_id)
    await state.set_state(AddMemberStates.telegram_id)
    await message.answer("Введите Telegram ID участника:", reply_markup=fsm_back_inline(), parse_mode=None)


@router.message(AddMemberStates.telegram_id)
async def add_member_tid(message: Message, state: FSMContext) -> None:
    try:
        tid = int((message.text or "").strip())
    except ValueError:
        await message.answer("Некорректный Telegram ID.", parse_mode=None)
        return
    await state.update_data(telegram_id=tid)
    await state.set_state(AddMemberStates.username)
    await message.answer(
        "Введите имя для отчётов:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.message(AddMemberStates.username)
async def add_member_username(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    uname = None if raw in ("", "-") else raw.lstrip("@")
    await state.update_data(username=uname)
    await state.set_state(AddMemberStates.contribution)
    await message.answer("Введите сумму вклада:", reply_markup=fsm_back_inline(), parse_mode=None)


@router.message(AddMemberStates.contribution)
async def add_member_contrib(message: Message, state: FSMContext) -> None:
    try:
        v = Decimal((message.text or "").strip().replace(",", "."))
    except InvalidOperation:
        await message.answer("Некорректная сумма.", parse_mode=None)
        return
    await state.update_data(contribution=v)
    await state.set_state(AddMemberStates.transfer)
    await message.answer("Введите сумму к переводу:", reply_markup=fsm_back_inline(), parse_mode=None)


@router.message(AddMemberStates.transfer)
async def add_member_transfer(message: Message, state: FSMContext) -> None:
    try:
        v = Decimal((message.text or "").strip().replace(",", "."))
    except InvalidOperation:
        await message.answer("Некорректная сумма.", parse_mode=None)
        return
    await state.update_data(transfer=v)
    await state.set_state(AddMemberStates.payout)
    await message.answer(
        "Введите выплату за день:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.message(AddMemberStates.payout)
async def add_member_payout(message: Message, state: FSMContext, session: AsyncSession) -> None:
    try:
        payout = Decimal((message.text or "").strip().replace(",", "."))
    except InvalidOperation:
        await message.answer("Некорректное число.", parse_mode=None)
        return
    data = await state.get_data()
    await state.clear()
    pool_id = data["pool_id"]
    pool = await session.get(Pool, pool_id)
    assert pool is not None
    participant = Participant(
        pool_id=pool.id,
        telegram_id=data["telegram_id"],
        telegram_username=data.get("username"),
        contribution_amount=data["contribution"],
        transfer_amount=data["transfer"],
        payout_per_day=payout,
        total_user_contributions=data["contribution"],
        total_transfer_amount=data["transfer"],
        balance=calculate_balance(data["contribution"], payout),
        is_active=True,
    )
    session.add(participant)
    await session.commit()
    await message.answer(f"Участник добавлен в «{pool.name}».", parse_mode=None)
    await _reply_main_menu(message, session)


@router.message(DeleteMemberStates.pool_id)
async def del_member_pool(message: Message, state: FSMContext) -> None:
    try:
        pool_id = int((message.text or "").strip())
    except ValueError:
        await message.answer("Нужен номер pool.", parse_mode=None)
        return
    await state.update_data(pool_id=pool_id)
    await state.set_state(DeleteMemberStates.telegram_id)
    await message.answer(
        "Введите Telegram ID участника:",
        reply_markup=fsm_back_inline(),
        parse_mode=None,
    )


@router.message(DeleteMemberStates.telegram_id)
async def del_member_tid(message: Message, state: FSMContext, session: AsyncSession) -> None:
    try:
        tid = int((message.text or "").strip())
    except ValueError:
        await message.answer("Некорректный ID.", parse_mode=None)
        return
    data = await state.get_data()
    await state.clear()
    await delete_participant(session, pool_id=data["pool_id"], telegram_id=tid)
    await message.answer("Готово.", parse_mode=None)
    await _reply_main_menu(message, session)


@router.message(StatsStates.pool_id)
async def stats_pool(message: Message, state: FSMContext, session: AsyncSession) -> None:
    if not await is_admin(session, message.from_user.id, message.from_user.username):
        await state.clear()
        return
    try:
        pool_id = int((message.text or "").strip())
    except ValueError:
        await message.answer("Нужен номер pool.", parse_mode=None)
        return
    pool = await session.get(Pool, pool_id)
    if pool is None:
        await message.answer("Pool не найден. Введите снова.", parse_mode=None)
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
    for p in participants:
        who = participant_short_label(p)
        lines.append(f"• 👤 {who}: 🆔 {p.telegram_id}, вклад {p.contribution_amount}")
    await state.clear()
    await message.answer("\n".join(lines), parse_mode=None)
    await _reply_main_menu(message, session)


@router.message(UpdateYieldStates.percent)
async def yield_percent(message: Message, state: FSMContext, session: AsyncSession) -> None:
    try:
        pct = Decimal((message.text or "").strip().replace(",", "."))
    except InvalidOperation:
        await message.answer("Некорректное число.", parse_mode=None)
        return
    data = await state.get_data()
    await state.clear()
    pool = await update_pool_yield(session, data["pool_id"], pct)
    await message.answer(
        f"📈 Доходность «{pool.name}» обновлена: {format_yield_percent(pool.daily_yield_percent)}%.",
        parse_mode=None,
    )
    await _reply_main_menu(message, session)


@router.message(ImportExcelStates.waiting_file)
async def import_step_file(message: Message, state: FSMContext, session: AsyncSession, bot) -> None:
    if not await is_admin(session, message.from_user.id, message.from_user.username):
        await state.clear()
        return
    if not message.document:
        await message.answer(
            "Пришлите файл:",
            parse_mode=None,
            reply_markup=fsm_back_inline(),
        )
        return
    doc = message.document
    name_lower = (doc.file_name or "").lower()
    if not (name_lower.endswith(".xlsx") or name_lower.endswith(".xls") or name_lower.endswith(".numbers")):
        await message.answer(
            "Нужен файл .xlsx или .numbers.",
            parse_mode=None,
            reply_markup=fsm_back_inline(),
        )
        return
    uid = uuid.uuid4().hex[:12]
    raw_name = doc.file_name or "file"
    safe_name = "".join(c for c in raw_name if c.isalnum() or c in "._-")[:80] or "file"
    root = Path(__file__).resolve().parent.parent
    upload_dir = root / "uploads"
    upload_dir.mkdir(exist_ok=True)
    destination = str(upload_dir / f"{uid}_{safe_name}")
    file_info = await bot.get_file(doc.file_id)
    await bot.download_file(file_info.file_path, destination)
    await state.update_data(import_temp_path=destination, import_file_name=raw_name)
    data = await state.get_data()
    target_pid = data.get("import_target_pool_id")
    if target_pid is not None:
        pool = await session.get(Pool, target_pid)
        fname = data.get("import_file_name") or "file"
        if pool is None:
            safe_unlink(destination)
            await state.clear()
            await message.answer("Pool не найден. Начните импорт снова.", parse_mode=None)
            await _reply_main_menu(message, session)
            return
        try:
            imported, skipped = await import_participants_file(session, pool, destination, fname)
        except (OSError, ValueError):
            safe_unlink(destination)
            await state.set_state(ImportExcelStates.waiting_file)
            await message.answer(
                "Файл не удалось обработать. Пришлите другой.",
                parse_mode=None,
                reply_markup=fsm_back_inline(),
            )
            return
        await state.clear()
        await message.answer(
            f"✅ Готово: обработано {imported}, пропущено {skipped}.",
            parse_mode=None,
        )
        await _reply_main_menu(message, session)
        return
    await state.set_state(ImportExcelStates.waiting_pool_id)
    await message.answer(
        "Введите номер pool:",
        parse_mode=None,
        reply_markup=fsm_back_inline(),
    )


@router.message(ImportExcelStates.waiting_pool_id, F.text)
async def import_step_pool_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    if not await is_admin(session, message.from_user.id, message.from_user.username):
        await state.clear()
        return
    try:
        pool_id = int((message.text or "").strip())
    except ValueError:
        await message.answer(
            "Нужен номер pool.",
            parse_mode=None,
            reply_markup=fsm_back_inline(),
        )
        return
    data = await state.get_data()
    path = data.get("import_temp_path")
    fname = data.get("import_file_name") or "file"
    pool = await session.get(Pool, pool_id)
    if pool is None:
        safe_unlink(path)
        await state.clear()
        await state.set_state(ImportExcelStates.waiting_file)
        await message.answer(
            "Такого pool нет. Пришлите файл снова.",
            parse_mode=None,
            reply_markup=fsm_back_inline(),
        )
        return
    try:
        imported, skipped = await import_participants_file(session, pool, path, fname)
    except (OSError, ValueError):
        safe_unlink(path)
        await state.clear()
        await state.set_state(ImportExcelStates.waiting_file)
        await message.answer(
            "Файл не удалось обработать. Пришлите другой.",
            parse_mode=None,
            reply_markup=fsm_back_inline(),
        )
        return
    await state.clear()
    await message.answer(
        f"✅ Готово: обработано {imported}, пропущено {skipped}.",
        parse_mode=None,
    )
    await _reply_main_menu(message, session)


@router.message(ImportExcelStates.waiting_pool_id)
async def import_step_pool_non_text(message: Message) -> None:
    await message.answer(
        "Введите номер pool:",
        parse_mode=None,
        reply_markup=fsm_back_inline(),
    )
