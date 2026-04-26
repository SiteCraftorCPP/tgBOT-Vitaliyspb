from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.models import Pool

FSM_BACK_CB = "fsm_back"

NAV_MAIN = "nav:main"
NAV_PEOPLE = "nav:people"
NAV_POOLS = "nav:pools"

ACT_ADD_MEMBER = "act:add_member"
ACT_DEL_MEMBER = "act:del_member"
ACT_ADD_POOL = "act:add_pool"
ACT_STATS = "act:stats"
ACT_CABINET = "act:cabinet"

BCCAN = "bccan"


def fsm_back_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="◀️ Назад", callback_data=FSM_BACK_CB)]]
    )


def main_menu_inline(*, is_admin: bool) -> InlineKeyboardMarkup:
    if not is_admin:
        return InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🏦 Личный кабинет", callback_data=ACT_CABINET)]]
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👥 Участники", callback_data=NAV_PEOPLE),
                InlineKeyboardButton(text="💼 Pools", callback_data=NAV_POOLS),
            ],
            [InlineKeyboardButton(text="📊 Отчёт", callback_data=ACT_STATS)],
        ]
    )


def people_section_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Добавить", callback_data=ACT_ADD_MEMBER),
                InlineKeyboardButton(text="➖ Удалить", callback_data=ACT_DEL_MEMBER),
            ],
            [InlineKeyboardButton(text="◀️ В меню", callback_data=NAV_MAIN)],
        ]
    )


def pools_nav_keyboard(pools: list[Pool]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for p in pools:
        label = f"💼 {p.name}"[:58]
        rows.append([InlineKeyboardButton(text=label, callback_data=f"poold:{p.id}")])
    rows.append([InlineKeyboardButton(text="➕ Создать pool", callback_data=ACT_ADD_POOL)])
    rows.append([InlineKeyboardButton(text="◀️ В меню", callback_data=NAV_MAIN)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pool_detail_keyboard(pool_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📣 Рассылка", callback_data=f"bcsel:{pool_id}")],
            [InlineKeyboardButton(text="📈 Доходность", callback_data=f"pyld:{pool_id}")],
            [InlineKeyboardButton(text="📥 Импорт файла", callback_data=f"pimp:{pool_id}")],
            [InlineKeyboardButton(text="🗑 Удалить pool", callback_data=f"pdel:{pool_id}")],
            [InlineKeyboardButton(text="◀️ К списку pools", callback_data=NAV_POOLS)],
        ]
    )


def broadcast_confirm_inline(pool_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправить", callback_data=f"bcsnd:{pool_id}")],
            [InlineKeyboardButton(text="◀️ Отмена", callback_data=BCCAN)],
        ]
    )
