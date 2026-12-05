import io
from pathlib import Path

from PIL import (
    Image,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
    ImageOps,
)

# Шрифт DejaVu лежит в проекте, чтобы кириллица работала на любой системе.
BUNDLED_FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "DejaVuSans-Bold.ttf"

FONT_CANDIDATES = [
    str(BUNDLED_FONT),
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]

VALID_STYLES = {"classic", "banner", "demotivator", "impact_yellow"}
VALID_FILTERS = {"none", "noir", "deepfried", "vignette", "retro"}


def _load_font(font_size: int):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, font_size)
            except OSError:
                continue
    try:
        # В Pillow 10.1+ у встроенного шрифта можно задать размер.
        return ImageFont.load_default(size=font_size)
    except TypeError:
        return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int):
    words = text.split()
    if not words:
        return []

    lines = []
    current_line = words[0]

    for word in words[1:]:
        test_line = f"{current_line} {word}"
        bbox = draw.textbbox((0, 0), test_line, font=font)
        line_width = bbox[2] - bbox[0]
        if line_width <= max_width:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word

    lines.append(current_line)
    return lines


def _layout(draw, caption: str, font_size: int, max_text_width: int):
    font = _load_font(font_size)
    lines = _wrap_text(draw, caption, font, max_text_width) or [caption]
    line_heights = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_heights.append(bbox[3] - bbox[1])
    line_spacing = max(6, int(font_size * 0.25))
    total_height = sum(line_heights) + line_spacing * (len(lines) - 1)
    return font, lines, line_heights, line_spacing, total_height


def _apply_filter(image: Image.Image, filter_name: str) -> Image.Image:
    if filter_name == "none" or filter_name not in VALID_FILTERS:
        return image

    w, h = image.size

    if filter_name == "noir":
        gray = ImageOps.grayscale(image)
        gray = ImageEnhance.Contrast(gray).enhance(1.55)
        return gray.convert("RGB")

    if filter_name == "deepfried":
        img = ImageEnhance.Color(image).enhance(2.6)
        img = ImageEnhance.Contrast(img).enhance(2.2)
        img = ImageEnhance.Sharpness(img).enhance(3.2)
        return img

    if filter_name == "vignette":
        mask = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(mask)
        pad_x = int(w * 0.12)
        pad_y = int(h * 0.12)
        draw.ellipse((pad_x, pad_y, w - pad_x, h - pad_y), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(radius=max(20, min(w, h) // 6)))
        dark = ImageEnhance.Brightness(image).enhance(0.35)
        return Image.composite(image, dark, mask)

    if filter_name == "retro":
        gray = ImageOps.grayscale(image)
        img = ImageOps.colorize(gray, black="#2c1d0e", white="#f5e6c8")
        return ImageEnhance.Contrast(img).enhance(1.15)

    return image


def _apply_demotivator_frame(image: Image.Image) -> Image.Image:
    """Добавляет классическую чёрную рамку демотиватора с тонкой белой обводкой."""
    w, h = image.size
    border = max(24, min(w, h) // 14)
    inner_pad = max(6, border // 4)
    bottom_extra = max(36, int(h * 0.14))

    canvas_w = w + border * 2
    canvas_h = h + border * 2 + bottom_extra
    canvas = Image.new("RGB", (canvas_w, canvas_h), "black")

    inner_box = (
        border - inner_pad,
        border - inner_pad,
        border + w + inner_pad,
        border + h + inner_pad,
    )
    draw = ImageDraw.Draw(canvas)
    draw.rectangle(inner_box, outline="white", width=2)
    canvas.paste(image, (border, border))
    return canvas


def create_meme_image(
    photo_bytes: bytes,
    caption: str,
    position: str = "bottom",
    style: str = "classic",
    filter_name: str = "none",
) -> bytes:
    """Добавляет подпись с выбранным стилем и фильтром и возвращает PNG."""
    style = style if style in VALID_STYLES else "classic"
    filter_name = filter_name if filter_name in VALID_FILTERS else "none"
    caption = caption.strip()

    with Image.open(io.BytesIO(photo_bytes)) as img:
        image = ImageOps.exif_transpose(img).convert("RGB")

    image = _apply_filter(image, filter_name)
    if style == "demotivator":
        image = _apply_demotivator_frame(image)
        position = "bottom"

    width, height = image.size
    draw = ImageDraw.Draw(image, "RGBA")

    font_size = max(24, min(width // 14, 72))
    horizontal_margin = max(20, int(width * 0.06))
    max_text_width = max(50, width - 2 * horizontal_margin)
    vertical_margin = max(20, int(height * 0.05))

    font, lines, line_heights, line_spacing, total_text_height = _layout(
        draw, caption, font_size, max_text_width
    )
    max_text_height = int(height * 0.8)
    while total_text_height > max_text_height and font_size > 14:
        font_size = max(14, int(font_size * 0.88))
        font, lines, line_heights, line_spacing, total_text_height = _layout(
            draw, caption, font_size, max_text_width
        )

    if style == "demotivator":
        current_y = max(12, height - total_text_height - max(12, vertical_margin // 2))
    elif position == "top":
        current_y = vertical_margin
    elif position == "center":
        current_y = max(16, (height - total_text_height) // 2)
    else:
        current_y = max(16, height - total_text_height - vertical_margin)

    if style == "banner":
        pad_x = max(12, font_size // 2)
        pad_y = max(8, font_size // 4)
        line_widths = []
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            line_widths.append(bbox[2] - bbox[0])
        block_w = max(line_widths) if line_widths else 0
        box_left = max(8, (width - block_w) // 2 - pad_x)
        box_right = min(width - 8, (width + block_w) // 2 + pad_x)
        box_top = max(8, current_y - pad_y)
        box_bottom = min(height - 8, current_y + total_text_height + pad_y)
        draw.rectangle((box_left, box_top, box_right, box_bottom), fill=(0, 0, 0, 175))

    if style == "demotivator":
        fill_color = "white"
        stroke_color = "black"
        stroke_width = 0
    elif style == "impact_yellow":
        fill_color = "#FFD400"
        stroke_color = "black"
        stroke_width = max(2, font_size // 12)
    else:
        fill_color = "white"
        stroke_color = "black"
        stroke_width = max(2, font_size // 14)

    for idx, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]
        x = (width - line_width) // 2

        draw.text(
            (x, current_y),
            line,
            font=font,
            fill=fill_color,
            stroke_width=stroke_width,
            stroke_fill=stroke_color,
        )
        current_y += line_heights[idx] + line_spacing

    output = io.BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return output.getvalue()