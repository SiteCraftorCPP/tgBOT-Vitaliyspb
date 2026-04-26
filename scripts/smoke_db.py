"""Проверка: подключение к БД и создание таблиц (без Telegram)."""
from __future__ import annotations

import asyncio

from app.database import engine
from app.models import Base


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("DB init OK")


if __name__ == "__main__":
    asyncio.run(main())
