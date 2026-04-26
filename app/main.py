from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path
from urllib.parse import urlparse

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.exceptions import TelegramNetworkError

from app.config import get_settings
from app.database import engine, sessionmaker
from app.handlers import admin_router, common_router, conversations_router, user_router
from app.models import Base
from app.services.pools import upsert_admin


def _proxy_log_label(proxy_url: str) -> str:
    try:
        u = urlparse(proxy_url)
        host = u.hostname or "?"
        port = u.port or ""
        return f"{u.scheme} {host}:{port}" if port else f"{u.scheme} {host}"
    except Exception:  # noqa: BLE001
        return "прокси (формат скрыт)"


async def _init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def _seed_admins() -> None:
    settings = get_settings()
    if not settings.admin_ids:
        return
    async with sessionmaker() as session:
        for admin_id in settings.admin_ids:
            await upsert_admin(session, telegram_id=admin_id, username=None, is_superuser=True)


async def main() -> None:
    settings = get_settings()
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is not configured")

    print("—" * 52)
    print("Пул-бот: инициализация…")

    await _init_db()
    print("База данных: таблицы готовы.")
    await _seed_admins()
    if settings.admin_ids:
        print(f"Админы из .env синхронизированы: {len(settings.admin_ids)} id.")

    proxy_url = settings.telegram_proxy_url
    # В aiogram 3.27 session должен быть BaseSession (например AiohttpSession), а не «голый» ClientSession
    if proxy_url:
        print(f"Сеть: прокси {_proxy_log_label(proxy_url)}")
        print("  (если будет «Server disconnected» — поставьте TELEGRAM_USE_PROXY=0 в .env)")
        bot = Bot(
            token=settings.bot_token,
            session=AiohttpSession(proxy=proxy_url, timeout=120.0),
            default=DefaultBotProperties(parse_mode="HTML"),
        )
    else:
        print("Сеть: без прокси → api.telegram.org")
        bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher(storage=MemoryStorage())

    class SessionMiddleware(BaseMiddleware):
        async def __call__(self, handler, event, data):
            async with sessionmaker() as session:
                data["session"] = session
                data["bot"] = bot
                return await handler(event, data)

    dp.update.middleware(SessionMiddleware())
    dp.include_router(common_router)
    dp.include_router(conversations_router)
    dp.include_router(admin_router)
    dp.include_router(user_router)

    try:
        timeout = max(5.0, float(settings.telegram_connect_timeout))
        print(f"Проверка связи с Telegram (таймаут {timeout:.0f} с)…")
        logging.info("getMe: запрос к Telegram API…")
        try:
            me = await asyncio.wait_for(bot.get_me(), timeout=timeout)
        except asyncio.TimeoutError:
            logging.error("getMe: таймаут — нет ответа от api.telegram.org")
            print()
            print("Не дождались ответа от Telegram (таймаут).")
            print("Частые причины: блокировка api.telegram.org (нужен VPN), файрвол, нет интернета.")
            print("Попробуйте VPN или снова TELEGRAM_USE_PROXY=1 с рабочим SOCKS.")
            print(f"Подробности в логе: {settings.log_file or 'консоль'}")
            return
        except TelegramNetworkError as exc:
            logging.exception("getMe: ошибка сети")
            print()
            print(f"Ошибка сети Telegram: {exc}")
            print("Проверьте VPN/прокси или доступность api.telegram.org.")
            return

        print(f"Telegram: OK — @{me.username or me.first_name} (id={me.id})")
        logging.info("getMe OK, id=%s username=%s", me.id, me.username)
        print("Запущен long polling. Ожидание сообщений…")
        print("Остановка: Ctrl+C")
        if settings.log_file.strip():
            print(f"Логи также пишутся в файл: {_log_file_full_path(settings.log_file)}")
        print("—" * 52)

        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        logging.info("HTTP-сессия бота закрыта")
        print("Бот остановлен.")


def _log_file_full_path(name: str) -> str:
    root = Path(__file__).resolve().parent.parent
    return str((root / name.strip()).resolve())


def run() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(level)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.handlers.clear()
    root.addHandler(sh)
    if settings.log_file.strip():
        path = Path(__file__).resolve().parent.parent / settings.log_file.strip()
        fh = logging.FileHandler(path, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Остановка по Ctrl+C")


if __name__ == "__main__":
    run()
