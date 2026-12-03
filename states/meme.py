from aiogram.fsm.state import State, StatesGroup


class MemeCreationState(StatesGroup):
    waiting_for_photo = State()
    waiting_for_position = State()
    waiting_for_caption = State()