from aiogram.fsm.state import State, StatesGroup


class AddPoolStates(StatesGroup):
    name = State()
    description = State()


class AddMemberStates(StatesGroup):
    pool_id = State()
    telegram_id = State()
    username = State()
    contribution = State()
    transfer = State()
    payout = State()


class DeleteMemberStates(StatesGroup):
    pool_id = State()
    telegram_id = State()


class StatsStates(StatesGroup):
    pool_id = State()


class UpdateYieldStates(StatesGroup):
    percent = State()


class ImportExcelStates(StatesGroup):
    waiting_file = State()
    waiting_pool_id = State()
