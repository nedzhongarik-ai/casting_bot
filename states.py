from aiogram.fsm.state import State, StatesGroup


class ApplyStates(StatesGroup):
    waiting_name = State()
    waiting_age = State()
    waiting_description = State()
    waiting_media = State()
    preview = State()


class AdminStates(StatesGroup):
    creating_title = State()
    creating_requirements = State()
    closing_chat_link = State()
    reopening_extra_criteria = State()
