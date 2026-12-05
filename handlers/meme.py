import asyncio
import html
import io
import random

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message
from keyboards.menu import (
    BTN_BACK,
    BTN_CREATE_MEME,
    BTN_FILTER_DEEPFRIED,
    BTN_FILTER_NOIR,
    BTN_FILTER_NONE,
    BTN_FILTER_RANDOM,
    BTN_FILTER_RETRO,
    BTN_FILTER_VIGNETTE,
    BTN_POS_BOTTOM,
    BTN_POS_CENTER,
    BTN_POS_TOP,
    BTN_QUICK_CLASSIC,
    BTN_RANDOM_CAPTION,
    BTN_STYLE_BANNER,
    BTN_STYLE_CLASSIC,
    BTN_STYLE_DEMOTIVATOR,
    BTN_STYLE_YELLOW,
    get_back_keyboard,
    get_caption_keyboard,
    get_filter_keyboard,
    get_main_keyboard,
    get_position_keyboard,
    get_style_keyboard,
)
from services import create_meme_image
from services.profile import can_use_generation, record_action
from states import MemeCreationState

router = Router()

STYLE_MAP = {
    BTN_STYLE_CLASSIC: ("classic", "Классика"),
    BTN_STYLE_BANNER: ("banner", "Плашка"),
    BTN_STYLE_DEMOTIVATOR: ("demotivator", "Демотиватор"),
    BTN_STYLE_YELLOW: ("impact_yellow", "Жёлтый импакт"),
}

POS_TEXT_MAP = {
    BTN_POS_TOP: ("top", "сверху"),
    BTN_POS_CENTER: ("center", "по центру"),
    BTN_POS_BOTTOM: ("bottom", "снизу"),
}

FILTER_MAP = {
    BTN_FILTER_NONE: ("none", "Без фильтра"),
    BTN_FILTER_NOIR: ("noir", "Ч/Б драма"),
    BTN_FILTER_DEEPFRIED: ("deepfried", "Пережаренный мем"),
    BTN_FILTER_VIGNETTE: ("vignette", "Виньетка"),
    BTN_FILTER_RETRO: ("retro", "Ретро"),
}

RANDOM_MEME_CAPTIONS = [
    "КОГДА СДЕЛАЛ УМНЫЙ ВИД, НО НИЧЕГО НЕ ПОНЯЛ",
    "ЭТО Я ПЫТАЮСЬ СОХРАНЯТЬ СПОКОЙСТВИЕ В ПЯТНИЦУ ВЕЧЕРОМ",
    "ПЛАН БЫЛ НАДЁЖНЫЙ КАК ШВЕЙЦАРСКИЕ ЧАСЫ",
    "ОЖИДАНИЕ И РЕАЛЬНОСТЬ В ОДНОМ КАДРЕ",
    "НЕ БАГ, А АВТОРСКОЕ ВИДЕНИЕ",
    "КОГДА СКАЗАЛИ ЧТО ДЕДЛАЙН БЫЛ ВЧЕРА",
    "ВСЕ ПОД КОНТРОЛЕМ (НЕТ)",
    "МОЁ ЛИЦО КОГДА ЗАПУСТИЛОСЬ С ПЕРВОГО РАЗА",
]


@router.message(F.text == BTN_CREATE_MEME)
async def start_create_meme(message: Message, state: FSMContext):
    await state.clear()
    if not message.from_user:
        return

    allowed, profile = can_use_generation(message.from_user.id)
    if not allowed:
        await message.answer(
            f"⏳ На сегодня дневной лимит исчерпан "
            f"({profile['used_today']}/{profile['daily_limit']}).\n"
            "Лимит обновится завтра — загляни в «👤 Профиль».",
            reply_markup=get_main_keyboard(),
        )
        return

    await state.set_state(MemeCreationState.waiting_for_photo)
    await message.answer(
        "<b>🎨 Конструктор мема — Шаг 1: Фотография</b>\n\n"
        f"Осталось на сегодня: <b>{profile['remaining_today']}</b> из {profile['daily_limit']}\n"
        "Отправь фото, из которого сделаем мем.",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_photo, F.text == BTN_BACK)
@router.message(MemeCreationState.waiting_for_style, F.text == BTN_BACK)
@router.message(MemeCreationState.waiting_for_position, F.text == BTN_BACK)
@router.message(MemeCreationState.waiting_for_filter, F.text == BTN_BACK)
@router.message(MemeCreationState.waiting_for_caption, F.text == BTN_BACK)
async def back_during_creation(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Создание мема отменено. Главное меню:",
        reply_markup=get_main_keyboard(),
    )


@router.message(MemeCreationState.waiting_for_photo, F.photo)
async def process_photo(message: Message, state: FSMContext, bot: Bot):
    if not message.photo:
        return
    photo = message.photo[-1]
    buffer = io.BytesIO()
    await bot.download(photo, destination=buffer)

    await state.update_data(photo_bytes=buffer.getvalue())
    await state.set_state(MemeCreationState.waiting_for_style)

    await message.answer(
        "<b>Шаг 2 — Стиль оформления</b>\n\n"
        "Фото получено! Выбери стиль мема или нажми <b>«⏩ Быстрый классический»</b>, "
        "чтобы сразу перейти к подписи:",
        reply_markup=get_style_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_photo)
async def process_photo_invalid(message: Message):
    await message.answer(
        "Нужна именно <b>фотография</b> — текст или стикер сюда не подойдут.",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_style, F.text == BTN_QUICK_CLASSIC)
async def process_quick_classic(message: Message, state: FSMContext):
    await state.update_data(
        meme_style="classic",
        style_label="Классика",
        text_position="bottom",
        filter_name="none",
        filter_label="Без фильтра",
    )
    await state.set_state(MemeCreationState.waiting_for_caption)
    await message.answer(
        "⚡ Включён быстрый режим (классика снизу, без фильтра).\n\n"
        "Напиши подпись для мема или нажми <b>«🎲 Случайная фраза»</b>:",
        reply_markup=get_caption_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_style, F.text.in_(STYLE_MAP.keys()))
async def process_style(message: Message, state: FSMContext):
    if not message.text:
        return
    style_key, style_label = STYLE_MAP[message.text]
    await state.update_data(meme_style=style_key, style_label=style_label)

    # У демотиватора текст всегда размещается снизу в чёрной рамке — пропускаем шаг позиции.
    if style_key == "demotivator":
        await state.update_data(text_position="bottom")
        await state.set_state(MemeCreationState.waiting_for_filter)
        await message.answer(
            f"Стиль: <b>{style_label}</b>.\n\n"
            "<b>Шаг 3 — Визуальный эффект</b>\n"
            "Выбери фильтр для фото:",
            reply_markup=get_filter_keyboard(),
            parse_mode="HTML",
        )
        return

    await state.set_state(MemeCreationState.waiting_for_position)
    await message.answer(
        f"Стиль: <b>{style_label}</b>.\n\n"
        "<b>Шаг 3 — Позиция текста</b>\n"
        "Где расположить подпись?",
        reply_markup=get_position_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_style)
async def process_style_invalid(message: Message):
    await message.answer(
        "Выбери стиль оформления на клавиатуре ниже:",
        reply_markup=get_style_keyboard(),
    )


@router.message(MemeCreationState.waiting_for_position, F.text.in_(POS_TEXT_MAP.keys()))
async def process_position(message: Message, state: FSMContext):
    if not message.text:
        return
    position_key, position_label = POS_TEXT_MAP[message.text]

    await state.update_data(text_position=position_key)
    await state.set_state(MemeCreationState.waiting_for_filter)

    await message.answer(
        f"Позиция: <b>{position_label}</b>.\n\n"
        "<b>Шаг 4 — Визуальный эффект</b>\n"
        "Выбери фильтр для фото или нажми <b>«🎲 Случайный эффект»</b>:",
        reply_markup=get_filter_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_position)
async def process_position_invalid(message: Message):
    await message.answer(
        "Выбери позицию текста на клавиатуре ниже:",
        reply_markup=get_position_keyboard(),
    )


@router.message(
    MemeCreationState.waiting_for_filter,
    F.text.in_(set(FILTER_MAP.keys()) | {BTN_FILTER_RANDOM}),
)
async def process_filter(message: Message, state: FSMContext):
    if not message.text:
        return

    if message.text == BTN_FILTER_RANDOM:
        filter_key, filter_label = random.choice(list(FILTER_MAP.values()))
    else:
        filter_key, filter_label = FILTER_MAP[message.text]

    await state.update_data(filter_name=filter_key, filter_label=filter_label)
    await state.set_state(MemeCreationState.waiting_for_caption)

    await message.answer(
        f"Эффект: <b>{filter_label}</b>.\n\n"
        "<b>Финальный шаг — Подпись</b>\n"
        "Напиши свой текст для мема или нажми <b>«🎲 Случайная фраза»</b>:",
        reply_markup=get_caption_keyboard(),
        parse_mode="HTML",
    )


@router.message(MemeCreationState.waiting_for_filter)
async def process_filter_invalid(message: Message):
    await message.answer(
        "Выбери фильтр на клавиатуре ниже:",
        reply_markup=get_filter_keyboard(),
    )


@router.message(MemeCreationState.waiting_for_caption, F.text)
async def process_caption(message: Message, state: FSMContext):
    if not message.text:
        return

    raw_text = message.text.strip()
    if not raw_text:
        await message.answer(
            "Текст пустой. Напиши фразу или нажми «🎲 Случайная фраза»:",
            reply_markup=get_caption_keyboard(),
        )
        return

    caption = (
        random.choice(RANDOM_MEME_CAPTIONS)
        if raw_text == BTN_RANDOM_CAPTION
        else raw_text
    )

    if not message.from_user:
        await state.clear()
        return

    user_id = message.from_user.id
    allowed, profile = can_use_generation(user_id)
    if not allowed:
        await state.clear()
        await message.answer(
            f"⏳ На сегодня дневной лимит исчерпан "
            f"({profile['used_today']}/{profile['daily_limit']}).\n"
            "Возвращайся завтра — подробности в «👤 Профиль».",
            reply_markup=get_main_keyboard(),
        )
        return

    data = await state.get_data()
    photo_bytes = data.get("photo_bytes")
    position = data.get("text_position", "bottom")
    style = data.get("meme_style", "classic")
    style_label = data.get("style_label", "Классика")
    filter_name = data.get("filter_name", "none")
    filter_label = data.get("filter_label", "Без фильтра")

    if not photo_bytes:
        await state.set_state(MemeCreationState.waiting_for_photo)
        await message.answer(
            "Фото не найдено в текущей сессии. Отправь фотографию заново:",
            reply_markup=get_back_keyboard(),
        )
        return

    result_bytes = await asyncio.to_thread(
        create_meme_image,
        photo_bytes,
        caption,
        position,
        style,
        filter_name,
    )
    await state.clear()

    result_file = BufferedInputFile(result_bytes, filename="meme.png")
    await message.answer_photo(
        photo=result_file,
        caption=(
            f"<b>Готово!</b> Твой мем собран.\n"
            f"Стиль: <b>{html.escape(style_label)}</b> • "
            f"Эффект: <b>{html.escape(filter_label)}</b>"
        ),
        reply_markup=get_main_keyboard(),
        parse_mode="HTML",
    )
    record_action(user_id, action_type="classic_meme", consume_limit=True)


@router.message(MemeCreationState.waiting_for_caption)
async def process_caption_invalid(message: Message):
    await message.answer(
        "Отправь подпись <b>текстовым сообщением</b> или нажми «🎲 Случайная фраза».",
        reply_markup=get_caption_keyboard(),
        parse_mode="HTML",
    )