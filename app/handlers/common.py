from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from app.keyboards import main_menu_inline
from app.menu_welcome import build_welcome_bundle
from app.services.access import is_allowed_user

router = Router()


@router.message(CommandStart())
async def start(message: Message, session: AsyncSession) -> None:
    if not await is_allowed_user(session, message.from_user.id, message.from_user.username):
        await message.answer("Доступ к боту ограничен.", parse_mode=None)
        return

    welcome, is_admin = await build_welcome_bundle(session, message.from_user.id)
    await message.answer(welcome, reply_markup=ReplyKeyboardRemove(), parse_mode=None)
    await message.answer("Выберите раздел:", reply_markup=main_menu_inline(is_admin=is_admin), parse_mode=None)


@router.message(Command("menu"))
async def cmd_menu(message: Message, session: AsyncSession) -> None:
    if not await is_allowed_user(session, message.from_user.id, message.from_user.username):
        await message.answer("Доступ к боту ограничен.", parse_mode=None)
        return
    _, is_admin = await build_welcome_bundle(session, message.from_user.id)
    await message.answer("Выберите раздел:", reply_markup=main_menu_inline(is_admin=is_admin), parse_mode=None)
