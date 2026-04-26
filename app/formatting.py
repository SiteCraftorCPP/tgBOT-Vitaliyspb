"""Единообразные подписи и строки для ответов бота."""
from __future__ import annotations

from decimal import Decimal

from aiogram.types import User

from app.models import Participant, Pool


def format_yield_percent(value: Decimal) -> str:
    """Доходность для экрана без лишних нулей (1.5 вместо 1.5000)."""
    s = format(Decimal(value), "f").rstrip("0").rstrip(".")
    return s if s else "0"


def format_pool_list_block(pool: Pool) -> str:
    """Один pool списком: строка на поле, с эмодзи в начале."""
    y = format_yield_percent(pool.daily_yield_percent)
    lines = [
        f"🆔 id {pool.id}",
        f"📛 {pool.name}",
        f"📈 доходность {y}%/день",
    ]
    return "\n".join(lines)


def format_pools_section_text(pools: list[Pool]) -> str:
    """Текст раздела «Pools» со списком для управления."""
    if not pools:
        return "💼 Pools\n\nПока нет pool. Нажмите «Создать»."
    blocks = "\n\n".join(format_pool_list_block(p) for p in pools)
    return f"💼 Текущие pools:\n\n{blocks}\n\nВыберите pool или действие:"


def participant_short_label(p: Participant) -> str:
    raw = (p.telegram_username or "").strip()
    if raw:
        return raw.lstrip("@")
    return str(p.telegram_id)


def cabinet_identity_match_values(tg_user: User) -> list[str]:
    """Значения для сопоставления с колонкой username в импорте (имя в учёте, не @telegram)."""
    out: list[str] = []
    if tg_user.username:
        out.append(tg_user.username.lstrip("@"))
    if tg_user.first_name:
        out.append(tg_user.first_name.strip())
    if tg_user.last_name:
        out.append(tg_user.last_name.strip())
    if tg_user.first_name and tg_user.last_name:
        out.append(f"{tg_user.first_name} {tg_user.last_name}".strip())
    seen: set[str] = set()
    unique: list[str] = []
    for s in out:
        if s and s.lower() not in seen:
            seen.add(s.lower())
            unique.append(s)
    return unique
