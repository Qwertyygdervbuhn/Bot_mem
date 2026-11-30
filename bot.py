import asyncio
import logging
from aiogram import Bot, Dispatcher
from config import load_config
from handlers import setup_routers


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    config = load_config()

    bot = Bot(token=config.bot_token)
    dp = Dispatcher()

    # Прокидываем config в хендлеры (ai_got_prompt получит его автоматически)
    dp["config"] = config

    dp.include_router(setup_routers())

    print("Бот 'Битва фраз' запущен...")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())