import os
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from config import Config
from keyboards.menu import (
    BTN_BACK,
    BTN_BUY_SUB,
    BTN_PROFILE,
    get_back_keyboard,
    get_main_keyboard,
    get_profile_keyboard,
)
from services.profile import (
    FREE_DAILY_LIMIT,
    PREMIUM_DAILY_LIMIT,
    get_or_create_profile,
    set_subscription,
)

profile_router = Router()

FREE_PLAN_CARD = (
    "🆓 <b>Бесплатный тариф</b>\n"
    "• Старт без вложений сразу после входа в бота\n"
    f"• До <b>{FREE_DAILY_LIMIT}</b> генераций в день (обычные мемы, ИИ-подписи и фразы)\n"
    "• Доступ ко всем базовым стилям оформления, фильтрам и позициям текста"
)

PAID_PLAN_CARD = (
    "💎 <b>Подписка</b>\n"
    f"• Увеличенный лимит — до <b>{PREMIUM_DAILY_LIMIT}</b> генераций в день\n"
    "• Комфортный темп для генерации ИИ-мемов и мемов подряд\n"
    "• Быстрый доступ к новым фичам и режимам бота"
)

BUY_SUB_CARD = (
    "🛒 <b>Оформление подписки</b>\n"
    f"Открой до <b>{PREMIUM_DAILY_LIMIT}</b> генераций в день — нажми кнопку <b>«Купить»</b> ниже."
)


def get_buy_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Купить",
                    callback_data="confirm_buy_sub",
                )
            ]
        ]
    )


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

    is_sub = bool(profile["is_subscribed"])
    sub_status = (
        "✅ Активна (Расширенный доступ)"
        if is_sub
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
        reply_markup=get_profile_keyboard(is_subscribed=is_sub),
    )


@profile_router.message(F.text == BTN_BUY_SUB)
async def on_buy_sub_click(message: Message, state: FSMContext) -> None:
    await state.clear()
    if not message.from_user:
        return

    profile = get_or_create_profile(message.from_user.id)
    is_sub = bool(profile["is_subscribed"])

    if is_sub:
        await message.answer(
            "✅ У тебя уже активна подписка! "
            f"Лимит на сегодня: <b>{profile['remaining_today']} / {profile['daily_limit']}</b>.",
            parse_mode="HTML",
            reply_markup=get_profile_keyboard(is_subscribed=True),
        )
        return

    await message.answer(FREE_PLAN_CARD, parse_mode="HTML")
    await message.answer(PAID_PLAN_CARD, parse_mode="HTML")
    await message.answer(
        BUY_SUB_CARD,
        parse_mode="HTML",
        reply_markup=get_buy_inline_keyboard(),
    )


@profile_router.callback_query(F.data == "confirm_buy_sub")
async def on_confirm_buy_sub(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer()
    if not callback.message:
        return

    await callback.message.answer(
        "💎 <b>Покупка подписки</b>\n\n"
        f"Подписка даёт до <b>{PREMIUM_DAILY_LIMIT}</b> генераций в день. "
        "Логика списания и подтверждения платежа подключается на стороне бэкенда.",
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