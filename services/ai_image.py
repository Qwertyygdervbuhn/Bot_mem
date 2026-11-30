import asyncio
import logging
import os
import random
from google import genai
from google.genai import errors, types
from services.meme_generator import create_meme_image

logging.getLogger("google_genai").setLevel(logging.WARNING)

try:
    from services.phrases import get_random_phrase
except ImportError:
    get_random_phrase = None

FALLBACK_PHRASES = [
    "КОГДА СДЕЛАЛ УМНЫЙ ВИД, НО ВСЁ ПОШЛО НЕ ПО ПЛАНУ",
    "ЭТО Я В ПОНЕДЕЛЬНИК УТРОМ ПЫТАЮСЬ ПОНЯТЬ ЧТО ПРОИСХОДИТ",
    "ОЖИДАНИЕ И РЕАЛЬНОСТЬ В ОДНОМ КАДРЕ",
    "КОГДА СКАЗАЛИ ЧТО ВСЁ ПОД КОНТРОЛЕМ",
    "НЕ В ЭТУ СМЕНУ, БРАТ",
]


def _fallback_caption() -> str:
    if callable(get_random_phrase):
        phrase = get_random_phrase()
        if isinstance(phrase, str) and phrase.strip():
            return phrase.strip()
    return random.choice(FALLBACK_PHRASES)


def _extract_text(response: object) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip().strip('"').strip("'").strip("`")

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        chunks = [
            getattr(part, "text", "").strip()
            for part in parts
            if isinstance(getattr(part, "text", None), str) and getattr(part, "text", "").strip()
        ]
        if chunks:
            return " ".join(chunks).strip('"').strip("'").strip("`")
    return ""


async def _generate_caption_with_gemini(
    api_key: str,
    photo_bytes: bytes,
    prompt: str,
) -> str | None:
    client = genai.Client(api_key=api_key)

    system_instruction = (
        "Ты генератор дерзких, угарных и живых мемных подписей для Telegram-бота «Битва фраз». "
        "Внимательно посмотри на фото и учти пожелание пользователя. "
        "Пиши в разговорном, жёстком и смешном мемном стиле, без канцелярита и скучных клише. "
        "Верни ТОЛЬКО готовую короткую подпись на русском языке (максимум 8–12 слов), "
        "без кавычек, списков, пояснений и самого текста запроса пользователя."
    )

    for delay in (1.5, 3):
        try:
            response = await client.aio.models.generate_content(
                model="gemini-3.8-flash",
                contents=[
                    types.Part.from_bytes(data=photo_bytes, mime_type="image/jpeg"),
                    f"Пожелание пользователя: {prompt}",
                ],
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=1.0,
                ),
            )
            caption = _extract_text(response)
            if caption and caption.lower() != prompt.strip().lower():
                return caption
            return None
        except errors.APIError as exc:
            if exc.code == 429:
                print("[Gemini gemini-3.8-flash] Лимит 429 — ухожу в запасную фразу.")
                return None
            if exc.code in (500, 503):
                print(f"[Gemini gemini-3.8-flash] APIError {exc.code}: временная перегрузка.")
                await asyncio.sleep(delay)
                continue
            raise

    return None


async def edit_photo_with_ai(
    photo_bytes: bytes,
    prompt: str,
) -> bytes:
    """Генерирует мемную подпись к фото через Gemini и рисует через Pillow."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise ValueError("Не задан GEMINI_API_KEY в файле .env")

    caption = await _generate_caption_with_gemini(
        api_key=api_key,
        photo_bytes=photo_bytes,
        prompt=prompt,
    )
    if not caption:
        caption = _fallback_caption()

    return create_meme_image(photo_bytes, caption)