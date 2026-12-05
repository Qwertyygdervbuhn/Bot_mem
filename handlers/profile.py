from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from keyboards.menu import BTN_BACK, BTN_PROFILE, get_back_keyboard, get_main_keyboard
from services.profile import get_or_create_profile

profile_router = Router()


@profile_router.message(F.text == BTN_BACK)
async def back_to_main_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Ты в главном меню «Битвы фраз». Выбирай действие на клавиатуре ниже:",
        reply_markup=get_main_keyboard(),
    )


@profile_router.message(F.text == BTN_PROFILE)
async def show_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    if user is None:
        await message.answer(
            "Не удалось определить профиль пользователя.",
            reply_markup=get_back_keyboard(),
        )
        return

    user_id = user.id
    full_name = user.full_name or "Игрок"
    profile = get_or_create_profile(user_id)

    sub_status = "✅ Активна (Расширенный доступ)" if profile["is_subscribed"] else "❌ Нет (Бесплатный тариф)"
    total_created = (
        profile["ai_memes_count"]
        + profile["classic_memes_count"]
        + profile["phrases_count"]
    )

    text = (
        f"👤 <b>Профиль: {full_name}</b>\n"
        f"🆔 ID: <code>{user_id}</code>\n\n"
        f"💎 <b>Подписка:</b> {sub_status}\n"
        f"⏳ <b>Дневной лимит генераций:</b> {profile['remaining_today']} из {profile['daily_limit']} доступно "
        f"(использовано сегодня: {profile['used_today']})\n\n"
        f"📊 <b>Твоя статистика:</b>\n"
        f"• 🤖 ИИ-мемов по фото: <b>{profile['ai_memes_count']}</b>\n"
        f"• 🎨 Обычных мемов: <b>{profile['classic_memes_count']}</b>\n"
        f"• 🎲 Сгенерировано фраз: <b>{profile['phrases_count']}</b>\n"
        f"• 🏆 Всего действий: <b>{total_created}</b>"
    )

    await message.answer(
        text,
        parse_mode="HTML",
        reply_markup=get_back_keyboard(),
    )


@profile_router.message()
async def fallback_recover_menu(message: Message, state: FSMContext) -> None:
    """Срабатывает, если бот перезапускался или сообщение не попало ни в один активный шаг."""
    await state.clear()
    await message.answer(
        "Бот обновился или диалог был сброшен. Нажми кнопку ниже, чтобы вернуться в главное меню без /start:",
        reply_markup=get_back_keyboard(),
    )