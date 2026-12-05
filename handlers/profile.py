import os
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from config import Config
from keyboards.menu import BTN_BACK, BTN_PROFILE, get_back_keyboard, get_main_keyboard
from services.profile import get_or_create_profile, set_subscription

profile_router = Router()


def _get_allowed_admin_ids(config: Config | None) -> set[int]:
    ids: set[int] = set()
    if config is not None:
        raw_ids = getattr(config, "admin_ids", None)
        if isinstance(raw_ids, (list, tuple, set)):
            for item in raw_ids:
                if str(item).strip().isdigit():
                    ids.add(int(str(item).strip()))
        elif isinstance(raw_ids, (int, str)) and str(raw_ids).strip().isdigit():
            ids.add(int(str(raw_ids).strip()))

        single_id = getattr(config, "admin_id", None)
        if single_id is not None and str(single_id).strip().isdigit():
            ids.add(int(str(single_id).strip()))

    if not ids:
        env_val = os.getenv("ADMIN_IDS", "")
        for part in env_val.split(","):
            if part.strip().isdigit():
                ids.add(int(part.strip()))
    return ids


def _parse_target_user_id(text: str | None, fallback_user_id: int) -> int:
    if not text:
        return fallback_user_id
    parts = text.split()
    if len(parts) > 1 and parts[1].strip().isdigit():
        return int(parts[1].strip())
    return fallback_user_id


@profile_router.message(Command("grant_sub"))
async def grant_subscription_cmd(
    message: Message, state: FSMContext, config: Config | None = None
) -> None:
    await state.clear()
    user = message.from_user
    if user is None:
        return

    allowed_ids = _get_allowed_admin_ids(config)
    if user.id not in allowed_ids:
        await message.answer(
            "⛔ Нет доступа к этой команде.",
            reply_markup=get_main_keyboard(),
        )
        return

    target_id = _parse_target_user_id(message.text, user.id)
    profile = set_subscription(target_id, subscribed=True)

    await message.answer(
        f"✅ Подписка активирована для ID <code>{target_id}</code>.\n"
        f"⏳ Лимит на сегодня: <b>{profile['remaining_today']} / {profile['daily_limit']}</b>",
        parse_mode="HTML",
        reply_markup=get_main_keyboard(),
    )


@profile_router.message(Command("revoke_sub"))
async def revoke_subscription_cmd(
    message: Message, state: FSMContext, config: Config | None = None
) -> None:
    await state.clear()
    user = message.from_user
    if user is None:
        return

    allowed_ids = _get_allowed_admin_ids(config)
    if user.id not in allowed_ids:
        return

    target_id = _parse_target_user_id(message.text, user.id)
    profile = set_subscription(target_id, subscribed=False)

    await message.answer(
        f"❌ Подписка отключена для ID <code>{target_id}</code>.\n"
        f"⏳ Лимит на сегодня: <b>{profile['remaining_today']} / {profile['daily_limit']}</b>",
        parse_mode="HTML",
        reply_markup=get_main_keyboard(),
    )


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

    sub_status = (
        "✅ Активна (Расширенный доступ)"
        if profile["is_subscribed"]
        else "❌ Нет (Бесплатный тариф)"
    )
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