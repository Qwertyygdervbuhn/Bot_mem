import asyncio
import io
import json
import logging
import os
import random
from dataclasses import dataclass

from google import genai
from google.genai import errors, types
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from config import DEFAULT_GEMINI_MODEL
from services.meme_generator import create_meme_image

logger = logging.getLogger(__name__)
logging.getLogger("google_genai").setLevel(logging.WARNING)

FALLBACK_MODELS = ("gemini-3.5-flash-lite", "gemini-3.6-flash")
RETRY_DELAYS = (1.5,)
REQUEST_TIMEOUT_S = 30
MAX_IMAGE_SIDE = 1600

EFFECT_LABELS: dict[str, str] = {
    "fire": "Огонь / пламя",
    "noir": "Ч/Б драма",
    "deepfried": "Пережаренный мем",
    "blur": "Размытие (блюр)",
    "vignette": "Виньетка",
    "retro": "Ретро / сепия",
    "pixel": "Пикселизация",
    "invert": "Негатив (инверсия)",
    "neon": "Кислотный контраст",
}

EFFECT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "fire": ("огон", "огня", "огнём", "плам", "поджиг", "fire"),
    "noir": ("чб", "ч/б", "черно-бел", "чёрно-бел", "нуар", "noir", "bw"),
    "deepfried": ("пережар", "шакал", "deepfried", "deep fried", "взорви"),
    "blur": ("блюр", "размыт", "размой", "blur"),
    "vignette": ("виньет", "затемн", "vignette"),
    "retro": ("ретро", "сепи", "старин", "винтаж", "retro", "sepia"),
    "pixel": ("пиксел", "8-бит", "8 бит", "pixel", "кубик"),
    "invert": ("негатив", "инверс", "invert"),
    "neon": ("кислот", "неон", "neon"),
}

SYSTEM_INSTRUCTION = (
    "Ты генератор дерзких, угарных и живых мемных подписей для Telegram-бота «Битва фраз». "
    "Внимательно посмотри на фото и учти пожелание пользователя. "
    "Пиши в разговорном, жёстком и смешном мемном стиле, без канцелярита и скучных клише. "
    "Визуальные эффекты добавляй ТОЛЬКО если пользователь прямо попросил об этом в своём запросе! "
    "Если пользователь просит только подпись/шутку без визуальных эффектов — верни \"effects\": []. "
    "Если пользователь попросил конкретный эффект (или несколько), выбери ключи ТОЛЬКО из списка: "
    "fire, noir, deepfried, blur, vignette, retro, pixel, invert, neon. "
    "Верни ТОЛЬКО валидный JSON вида: "
    '{"caption": "КОРОТКАЯ ПОДПИСЬ НА РУССКОМ (МАКСИМУМ 8-12 СЛОВ)", "effects": []} '
    "без markdown-обёртки ```json, без пояснений и без текста запроса пользователя."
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
    effects: tuple[str, ...] = ()
    effect_label: str = "Без эффекта"
    note: str | None = None


def _fallback_caption() -> str:
    return random.choice(FALLBACK_PHRASES)


def _extract_explicit_effects(prompt: str) -> list[str]:
    """Возвращает только те эффекты, которые пользователь явно запросил в тексте."""
    p = prompt.lower()
    found: list[str] = []
    for effect_key, keywords in EFFECT_KEYWORDS.items():
        if any(word in p for word in keywords):
            found.append(effect_key)
    return found


def _format_effects_label(effects: tuple[str, ...]) -> str:
    if not effects:
        return "Без эффекта"
    return ", ".join(EFFECT_LABELS[e] for e in effects if e in EFFECT_LABELS) or "Без эффекта"


def _apply_effects(photo_bytes: bytes, effects: tuple[str, ...]) -> bytes:
    """Накладывает запрошенные эффекты последовательно; если список пуст — возвращает фото без изменений."""
    valid_effects = [e for e in effects if e in EFFECT_LABELS]
    if not valid_effects:
        return photo_bytes

    with Image.open(io.BytesIO(photo_bytes)) as raw_img:
        img = ImageOps.exif_transpose(raw_img).convert("RGB")

        for effect in valid_effects:
            w, h = img.size

            if effect == "fire":
                warm = ImageEnhance.Color(img).enhance(1.85)
                warm = ImageEnhance.Contrast(warm).enhance(1.35)
                overlay = Image.new("RGB", (w, h), (0, 0, 0))
                draw = ImageDraw.Draw(overlay)
                flame_top = int(h * 0.4)
                for y in range(flame_top, h):
                    ratio = (y - flame_top) / max(1, h - flame_top)
                    r = int(255 * min(1.0, ratio * 1.45))
                    g = int(150 * (ratio ** 1.6))
                    b = int(15 * (ratio ** 2.5))
                    draw.line([(0, y), (w, y)], fill=(r, g, b))
                overlay = overlay.filter(
                    ImageFilter.GaussianBlur(radius=max(12, min(w, h) // 25))
                )
                img = Image.blend(warm, overlay, alpha=0.38)

            elif effect == "noir":
                gray = ImageOps.grayscale(img)
                gray = ImageEnhance.Contrast(gray).enhance(1.6)
                img = gray.convert("RGB")

            elif effect == "deepfried":
                img = ImageEnhance.Color(img).enhance(2.8)
                img = ImageEnhance.Contrast(img).enhance(2.3)
                img = ImageEnhance.Sharpness(img).enhance(3.5)
                tmp = io.BytesIO()
                img.save(tmp, format="JPEG", quality=18)
                tmp.seek(0)
                img = Image.open(tmp).convert("RGB")

            elif effect == "blur":
                radius = max(3, min(w, h) // 70)
                img = img.filter(ImageFilter.GaussianBlur(radius=radius))

            elif effect == "vignette":
                mask = Image.new("L", (w, h), 0)
                draw = ImageDraw.Draw(mask)
                pad_x = int(w * 0.12)
                pad_y = int(h * 0.12)
                draw.ellipse((pad_x, pad_y, w - pad_x, h - pad_y), fill=255)
                mask = mask.filter(ImageFilter.GaussianBlur(radius=max(20, min(w, h) // 6)))
                dark = ImageEnhance.Brightness(img).enhance(0.32)
                img = Image.composite(img, dark, mask)

            elif effect == "retro":
                gray = ImageOps.grayscale(img)
                img = ImageOps.colorize(gray, black="#2b1d0e", white="#f5e6c8")
                img = ImageEnhance.Contrast(img).enhance(1.15)

            elif effect == "pixel":
                pixel_w = max(32, w // 14)
                pixel_h = max(32, h // 14)
                small = img.resize((pixel_w, pixel_h), resample=Image.Resampling.BILINEAR)
                img = small.resize((w, h), resample=Image.Resampling.NEAREST)

            elif effect == "invert":
                img = ImageOps.invert(img)

            elif effect == "neon":
                img = ImageEnhance.Color(img).enhance(2.4)
                img = ImageEnhance.Contrast(img).enhance(1.5)
                img = ImageEnhance.Brightness(img).enhance(1.1)

        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()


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


def _parse_ai_payload(raw_text: str, prompt: str) -> tuple[str, tuple[str, ...]]:
    """Извлекает подпись и список эффектов только если пользователь просил эффекты."""
    explicit = _extract_explicit_effects(prompt)
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            caption = _clean(str(data.get("caption", "")))
            raw_effects = data.get("effects")
            if raw_effects is None and "effect" in data:
                single = str(data.get("effect", "")).strip().lower()
                raw_effects = [single] if single and single != "none" else []

            if not explicit:
                return caption, ()

            allowed_from_ai: list[str] = []
            if isinstance(raw_effects, list):
                for item in raw_effects:
                    key = str(item).strip().lower()
                    if key in EFFECT_LABELS and key in explicit and key not in allowed_from_ai:
                        allowed_from_ai.append(key)

            final_effects = tuple(allowed_from_ai or explicit)
            return caption, final_effects
    except json.JSONDecodeError:
        pass

    return _clean(raw_text), tuple(explicit)


def _extract_text(response: object) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        chunks = []
        for part in parts:
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text.strip() and not getattr(part, "thought", False):
                chunks.append(part_text.strip())
        if chunks:
            return " ".join(chunks)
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


async def _generate_caption_and_effects(
    api_key: str,
    model: str,
    image_bytes: bytes,
    prompt: str,
) -> tuple[str | None, tuple[str, ...], str | None]:
    """Возвращает (подпись, эффекты, None) при успехе или (None, эффекты_из_промпта, причина)."""
    explicit_effects = tuple(_extract_explicit_effects(prompt))
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_S * 1000),
    )
    models = [model, *[m for m in FALLBACK_MODELS if m != model]]
    note: str | None = None

    for current_model in models:
        for delay in (*RETRY_DELAYS, None):
            try:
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
                    return None, explicit_effects, "достигнут лимит запросов Gemini (код 429)"
                if code in (500, 503):
                    if delay is not None:
                        await asyncio.sleep(delay)
                        continue
                    break
                if code == 404:
                    break
                return None, explicit_effects, note
            except asyncio.TimeoutError:
                logger.error(
                    "Gemini не ответил за %s с (model=%s)", REQUEST_TIMEOUT_S + 5, current_model
                )
                return None, explicit_effects, "Gemini не ответил вовремя"
            except Exception:
                logger.exception("Неожиданная ошибка при обращении к Gemini")
                return None, explicit_effects, "не удалось связаться с Gemini"

            raw_text = _extract_text(response)
            caption, effects = _parse_ai_payload(raw_text, prompt)
            if caption and caption.lower() != prompt.strip().lower():
                return caption, effects, None

            reason = _block_reason(response)
            logger.warning(
                "Gemini вернул пустой ответ model=%s block_reason=%s", current_model, reason
            )
            return None, explicit_effects, "Gemini не смог придумать подпись к этому фото"

    return None, explicit_effects, note


async def edit_photo_with_ai(
    photo_bytes: bytes,
    prompt: str,
    api_key: str | None = None,
    model: str | None = None,
) -> AiMemeResult:
    """Генерирует подпись через Gemini и накладывает эффекты только по просьбе пользователя."""
    api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise ValueError("Не задан GEMINI_API_KEY в файле .env")
    model = (model or os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL

    image_for_ai = await asyncio.to_thread(_prepare_image, photo_bytes)

    caption, effects, note = await _generate_caption_and_effects(
        api_key=api_key,
        model=model,
        image_bytes=image_for_ai,
        prompt=prompt,
    )
    used_ai = caption is not None
    if not caption:
        caption = _fallback_caption()

    processed_photo = await asyncio.to_thread(_apply_effects, photo_bytes, effects)
    result_bytes = await asyncio.to_thread(create_meme_image, processed_photo, caption)

    return AiMemeResult(
        image_bytes=result_bytes,
        caption=caption,
        used_ai=used_ai,
        effects=effects,
        effect_label=_format_effects_label(effects),
        note=None if used_ai else note,
    )