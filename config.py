import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"


@dataclass(frozen=True)
class Config:
    bot_token: str
    gemini_api_key: str
    gemini_model: str = DEFAULT_GEMINI_MODEL


def load_config() -> Config:
    token = (os.getenv("BOT_TOKEN") or "").strip()
    if not token:
        raise RuntimeError("Не найден BOT_TOKEN в файле .env или переменных окружения")

    gemini_api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gemini_api_key:
        raise RuntimeError(
            "Не найден GEMINI_API_KEY в файле .env или переменных окружения"
        )

    gemini_model = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL

    return Config(
        bot_token=token,
        gemini_api_key=gemini_api_key,
        gemini_model=gemini_model,
    )