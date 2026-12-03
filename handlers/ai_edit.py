import html
import io
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message

from config import Config
from keyboards.menu import BTN_AI_EDIT, BTN_BACK, get_back_keyboard, get_main_keyboard
from services.ai_image import edit_photo_with_ai
from states.ai_states import AiPhotoState

logger = logging.getLogger(__name__)
router = Router()


@router.message(F.text == BTN_AI_EDIT)
async def start_ai_edit(message: Message, state: FSMContext) -> None:
    await state.set_state(AiPhotoState.waiting_for_photo)
    await message.answer(
        "<b>🤖 ИИ-обработка фото</b>\n\n"
        "Шаг 1 из 2: отправь фотографию, на которую нужно добавить подпись.",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )


@router.message(AiPhotoState.waiting_for_photo, F.text == BTN_BACK)
@router.message(AiPhotoState.waiting_for_prompt, F.text == BTN_BACK)
async def cancel_ai_edit(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Отменено. Возвращаю в главное меню:",
        reply_markup=get_main_keyboard(),
    )


@router.message(AiPhotoState.waiting_for_photo, F.photo)
async def ai_got_photo(message: Message, state: FSMContext) -> None:
    if not message.photo or not message.bot:
        return

    photo = message.photo[-1]
    buf = io.BytesIO()
    await message.bot.download(photo, destination=buf)

    await state.update_data(photo_bytes=buf.getvalue())
    await state.set_state(AiPhotoState.waiting_for_prompt)
    await message.answer(
        "Шаг 2 из 2: напиши, какую подпись или идею придумать к фото "
        "(например: <i>«угарная подпись»</i>).",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )


@router.message(AiPhotoState.waiting_for_photo)
async def ai_wrong_input_photo(message: Message) -> None:
    await message.answer(f"Пожалуйста, отправь именно фотографию или нажми «{BTN_BACK}».")


@router.message(AiPhotoState.waiting_for_prompt, F.text)
async def ai_got_prompt(message: Message, state: FSMContext, config: Config) -> None:
    prompt = (message.text or "").strip()
    if not prompt:
        await message.answer("Напиши текстовый запрос для обработки фото:")
        return

    data = await state.get_data()
    photo_bytes = data.get("photo_bytes")
    if not photo_bytes:
        await state.set_state(AiPhotoState.waiting_for_photo)
        await message.answer("Фото не найдено, отправь его заново:")
        return

    wait_msg = await message.answer("⏳ Gemini придумывает подпись и рисую мем...")
    try:
        result = await edit_photo_with_ai(
            photo_bytes=photo_bytes,
            prompt=prompt,
            api_key=config.gemini_api_key,
            model=config.gemini_model,
        )
        await state.clear()

        caption = f"<b>Готово!</b>\nЗапрос: <i>{html.escape(prompt)}</i>"
        if not result.used_ai:
            reason = html.escape(result.note or "ИИ недоступен")
            caption += f"\n\n⚠️ Подпись случайная: {reason}."

        await message.answer_photo(
            photo=BufferedInputFile(result.image_bytes, filename="ai_meme.png"),
            caption=caption,
            reply_markup=get_main_keyboard(),
            parse_mode="HTML",
        )
    except ValueError as exc:
        # Ожидаемые ошибки: нечитаемое фото, не задан ключ. Текст безопасен для пользователя.
        logger.warning("Не удалось обработать фото: %s", exc)
        await state.clear()
        await message.answer(
            "❌ Не получилось обработать это фото. Попробуй отправить другое.",
            reply_markup=get_main_keyboard(),
        )
    except Exception:
        # Технические детали только в лог, пользователю общее сообщение.
        logger.exception("Ошибка при ИИ-обработке фото")
        await state.clear()
        await message.answer(
            "❌ Что-то пошло не так при создании мема. Попробуй ещё раз чуть позже.",
            reply_markup=get_main_keyboard(),
        )
    finally:
        try:
            await wait_msg.delete()
        except Exception:
            pass