from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

BTN_CREATE_MEME = "🎨 Создать мем"
BTN_RANDOM_ROAST = "🎲 Рандомное ругательство"
BTN_AI_EDIT = "🤖 ИИ-обработка фото"
BTN_PROFILE = "👤 Профиль"
BTN_ABOUT = "📖 О проекте"
BTN_BACK = "↩️ В главное меню"
BTN_BUY_SUB = "💎 Купить подписку"

# Стили оформления
BTN_STYLE_CLASSIC = "✨ Классика"
BTN_STYLE_BANNER = "⬛ Плашка"
BTN_STYLE_DEMOTIVATOR = "🖼 Демотиватор"
BTN_STYLE_YELLOW = "💛 Жёлтый импакт"
BTN_QUICK_CLASSIC = "⏩ Быстрый классический"

# Позиции текста
BTN_POS_TOP = "⬆️ Сверху"
BTN_POS_CENTER = "⏺ Центр"
BTN_POS_BOTTOM = "⬇️ Снизу"

# Фильтры картинки
BTN_FILTER_NONE = "🚫 Без фильтра"
BTN_FILTER_NOIR = "🎬 Ч/Б драма"
BTN_FILTER_DEEPFRIED = "🔥 Пережарить"
BTN_FILTER_VIGNETTE = "🌑 Виньетка"
BTN_FILTER_RETRO = "🎞 Ретро"
BTN_FILTER_RANDOM = "🎲 Случайный эффект"

# Подпись
BTN_RANDOM_CAPTION = "🎲 Случайная фраза"


def get_main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_CREATE_MEME), KeyboardButton(text=BTN_AI_EDIT)],
            [KeyboardButton(text=BTN_RANDOM_ROAST), KeyboardButton(text=BTN_PROFILE)],
            [KeyboardButton(text=BTN_ABOUT)],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Выбери действие на клавиатуре...",
    )


def get_profile_keyboard(is_subscribed: bool = False) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    if not is_subscribed:
        rows.append([KeyboardButton(text=BTN_BUY_SUB)])
    rows.append([KeyboardButton(text=BTN_BACK)])

    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Выбери действие в профиле...",
    )


def get_back_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_BACK)],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Нажми «В главное меню» для отмены...",
    )


def get_style_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_STYLE_CLASSIC), KeyboardButton(text=BTN_STYLE_BANNER)],
            [KeyboardButton(text=BTN_STYLE_DEMOTIVATOR), KeyboardButton(text=BTN_STYLE_YELLOW)],
            [KeyboardButton(text=BTN_QUICK_CLASSIC)],
            [KeyboardButton(text=BTN_BACK)],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Выбери стиль мема...",
    )


def get_position_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=BTN_POS_TOP),
                KeyboardButton(text=BTN_POS_CENTER),
                KeyboardButton(text=BTN_POS_BOTTOM),
            ],
            [KeyboardButton(text=BTN_BACK)],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Выбери позицию текста...",
    )


def get_filter_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_FILTER_NONE), KeyboardButton(text=BTN_FILTER_NOIR)],
            [KeyboardButton(text=BTN_FILTER_DEEPFRIED), KeyboardButton(text=BTN_FILTER_VIGNETTE)],
            [KeyboardButton(text=BTN_FILTER_RETRO), KeyboardButton(text=BTN_FILTER_RANDOM)],
            [KeyboardButton(text=BTN_BACK)],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Выбери фильтр для фото...",
    )


def get_caption_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_RANDOM_CAPTION)],
            [KeyboardButton(text=BTN_BACK)],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Напиши подпись или нажми «Случайная фраза»...",
    )