import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"


def _parse_admin_ids(raw_value: str) -> tuple[int, ...]:
    ids: list[int] = []
    for part in raw_value.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            user_id = int(cleaned)
            if user_id not in ids:
                ids.append(user_id)
    return tuple(ids)


@dataclass(frozen=True)
class Config:
    bot_token: str
    gemini_api_key: str
    gemini_model: str = DEFAULT_GEMINI_MODEL
    admin_ids: tuple[int, ...] = ()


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
    admin_ids = _parse_admin_ids(os.getenv("ADMIN_IDS", ""))

    return Config(
        bot_token=token,
        gemini_api_key=gemini_api_key,
        gemini_model=gemini_model,
        admin_ids=admin_ids,
    )