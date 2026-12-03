import asyncio
import io
import logging
import os
import random
from dataclasses import dataclass

from google import genai
from google.genai import errors, types
from PIL import Image, ImageOps, UnidentifiedImageError

from config import DEFAULT_GEMINI_MODEL
from services.meme_generator import create_meme_image

logger = logging.getLogger(__name__)
logging.getLogger("google_genai").setLevel(logging.WARNING)

# Если основная модель вернула 404 или осталась перегруженной (503), пробуем эти по очереди.
FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.6-flash")
# Паузы между повторами при временных ошибках 500/503.
RETRY_DELAYS = (1.5,)
# Сколько секунд ждать ответа Gemini. Без таймаута бот может «думать» бесконечно,
# если сеть или API зависли.
REQUEST_TIMEOUT_S = 30
# Больше этого размера по длинной стороне фото перед отправкой уменьшаем.
MAX_IMAGE_SIDE = 1600

SYSTEM_INSTRUCTION = (
    "Ты генератор дерзких, угарных и живых мемных подписей для Telegram-бота «Битва фраз». "
    "Внимательно посмотри на фото и учти пожелание пользователя. "
    "Пиши в разговорном, жёстком и смешном мемном стиле, без канцелярита и скучных клише. "
    "Верни ТОЛЬКО готовую короткую подпись на русском языке (максимум 8–12 слов), "
    "без кавычек, списков, пояснений и самого текста запроса пользователя."
)

FALLBACK_PHRASES = [
    "КОГДА СДЕЛАЛ УМНЫЙ ВИД, НО ВСЁ ПОШЛО НЕ ПО ПЛАНУ",
    "ЭТО Я В ПОНЕДЕЛЬНИК УТРОМ ПЫТАЮСЬ ПОНЯТЬ ЧТО ПРОИСХОДИТ",
    "ОЖИДАНИЕ И РЕАЛЬНОСТЬ В ОДНОМ КАДРЕ",
    "КОГДА СКАЗАЛИ ЧТО ВСЁ ПОД КОНТРОЛЕМ",
    "НЕ В ЭТУ СМЕНУ, БРАТ",
]


@dataclass(frozen=True)
class AiMemeResult:
    image_bytes: bytes
    caption: str
    used_ai: bool
    # Если подпись не от Gemini: короткая причина для пользователя (без технических деталей).
    note: str | None = None


def _fallback_caption() -> str:
    return random.choice(FALLBACK_PHRASES)


def _prepare_image(photo_bytes: bytes) -> bytes:
    """Приводит фото к корректному JPEG разумного размера для отправки в Gemini."""
    try:
        with Image.open(io.BytesIO(photo_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=90)
            return buf.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Не удалось прочитать изображение") from exc


def _clean(text: str) -> str:
    return text.strip().strip("\"'`«»").strip()


def _extract_text(response: object) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return _clean(text)

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        chunks = []
        for part in parts:
            part_text = getattr(part, "text", None)
            # Пропускаем «мысли» модели, если они приходят отдельными частями.
            if isinstance(part_text, str) and part_text.strip() and not getattr(part, "thought", False):
                chunks.append(part_text.strip())
        if chunks:
            return _clean(" ".join(chunks))
    return ""


def _block_reason(response: object) -> str | None:
    feedback = getattr(response, "prompt_feedback", None)
    reason = getattr(feedback, "block_reason", None)
    return str(reason) if reason else None


def _note_for_code(code: int | None) -> str:
    if code in (401, 403):
        return f"Gemini не принял ключ или доступ (код {code})"
    if code == 404:
        return "модель Gemini не найдена (код 404)"
    if code == 400:
        return "Gemini отклонил запрос (код 400)"
    if code in (500, 503):
        return f"Gemini временно перегружен (код {code})"
    return f"ошибка Gemini (код {code})" if code else "ошибка Gemini"


async def _generate_caption(
    api_key: str,
    model: str,
    image_bytes: bytes,
    prompt: str,
) -> tuple[str | None, str | None]:
    """Возвращает (подпись, None) при успехе или (None, причина) при неудаче.
    Технические детали пишутся в лог, а не отдаются пользователю."""
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_S * 1000),  # в миллисекундах
    )
    models = [model, *[m for m in FALLBACK_MODELS if m != model]]
    note: str | None = None

    for current_model in models:
        for delay in (*RETRY_DELAYS, None):
            try:
                # temperature/top_p/top_k у новых моделей Gemini устарели и не передаются.
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=current_model,
                        contents=[
                            types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                            f"Пожелание пользователя: {prompt}",
                        ],
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_INSTRUCTION,
                        ),
                    ),
                    timeout=REQUEST_TIMEOUT_S + 5,
                )
            except errors.APIError as exc:
                code = getattr(exc, "code", None)
                logger.error(
                    "Gemini APIError model=%s code=%s message=%s",
                    current_model,
                    code,
                    getattr(exc, "message", exc),
                )
                note = _note_for_code(code)
                if code == 429:
                    return None, "достигнут лимит запросов Gemini (код 429)"
                if code in (500, 503):
                    if delay is not None:
                        await asyncio.sleep(delay)
                        continue
                    break  # повторы исчерпаны, пробуем следующую модель из списка
                if code == 404:
                    break  # модель не найдена, пробуем следующую
                return None, note
            except asyncio.TimeoutError:
                logger.error(
                    "Gemini не ответил за %s с (model=%s)", REQUEST_TIMEOUT_S + 5, current_model
                )
                return None, "Gemini не ответил вовремя"
            except Exception:
                logger.exception("Неожиданная ошибка при обращении к Gemini")
                return None, "не удалось связаться с Gemini"

            caption = _extract_text(response)
            if caption and caption.lower() != prompt.strip().lower():
                return caption, None

            reason = _block_reason(response)
            logger.warning(
                "Gemini вернул пустой ответ model=%s block_reason=%s", current_model, reason
            )
            return None, "Gemini не смог придумать подпись к этому фото"

    return None, note


async def edit_photo_with_ai(
    photo_bytes: bytes,
    prompt: str,
    api_key: str | None = None,
    model: str | None = None,
) -> AiMemeResult:
    """Генерирует мемную подпись через Gemini и рисует её через Pillow.
    Если Gemini недоступен, подставляет запасную фразу и объясняет причину в note."""
    api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise ValueError("Не задан GEMINI_API_KEY в файле .env")
    model = (model or os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL

    image_for_ai = await asyncio.to_thread(_prepare_image, photo_bytes)

    caption, note = await _generate_caption(
        api_key=api_key,
        model=model,
        image_bytes=image_for_ai,
        prompt=prompt,
    )
    used_ai = caption is not None
    if not caption:
        caption = _fallback_caption()

    # Pillow синхронный: выносим в поток, чтобы не блокировать бота.
    result_bytes = await asyncio.to_thread(create_meme_image, photo_bytes, caption)
    return AiMemeResult(
        image_bytes=result_bytes,
        caption=caption,
        used_ai=used_ai,
        note=None if used_ai else note,
    )