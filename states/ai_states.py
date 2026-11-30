from aiogram.fsm.state import State, StatesGroup


class AiPhotoState(StatesGroup):
    waiting_for_photo = State()
    waiting_for_prompt = State()