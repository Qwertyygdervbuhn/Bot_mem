import html
import io
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, Message

from keyboards.menu import BTN_AI_EDIT, BTN_BACK, get_back_keyboard, get_main_keyboard
from services.ai_image import edit_photo_with_ai
from states.ai_states import AiPhotoState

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
    file_info = await message.bot.get_file(photo.file_id)

    buf = io.BytesIO()
    await message.bot.download_file(file_info.file_path, destination=buf)

    await state.update_data(photo_bytes=buf.getvalue())
    await state.set_state(AiPhotoState.waiting_for_prompt)
    await message.answer(
        "Шаг 2 из 2: напиши, какую подпись или идею придумать к фото "
        "(например: <i>«угарная подпись с динамикой цены на монету»</i>).",
        reply_markup=get_back_keyboard(),
        parse_mode="HTML",
    )


@router.message(AiPhotoState.waiting_for_photo)
async def ai_wrong_input_photo(message: Message) -> None:
    await message.answer(f"Пожалуйста, отправь именно фотографию или нажми «{BTN_BACK}».")


@router.message(AiPhotoState.waiting_for_prompt, F.text)
async def ai_got_prompt(message: Message, state: FSMContext) -> None:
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
        result_bytes = await edit_photo_with_ai(
            photo_bytes=photo_bytes,
            prompt=prompt,
        )
        await state.clear()
        await message.answer_photo(
            photo=BufferedInputFile(result_bytes, filename="ai_meme.png"),
            caption=f"<b>Готово!</b>\nЗапрос: <i>{html.escape(prompt)}</i>",
            reply_markup=get_main_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:
        await state.clear()
        await message.answer(
            f"❌ Ошибка при генерации:\n<code>{html.escape(str(exc))}</code>",
            reply_markup=get_main_keyboard(),
            parse_mode="HTML",
        )
    finally:
        await wait_msg.delete()