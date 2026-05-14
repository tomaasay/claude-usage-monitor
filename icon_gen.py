from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 64
GIF_SCALE = 1.25

ICONS_DIR = Path(__file__).parent / "icons"
CLAUDE_GIF = ICONS_DIR / "claude.gif"

COLOR_INACTIVE_BG = (55, 55, 55, 220)
COLOR_ACTIVE_BG = (220, 100, 30, 255)
COLOR_TEXT = (255, 255, 255, 255)
COLOR_WORKING = (255, 200, 45, 255)
COLOR_CONNECTED = (70, 220, 110, 255)
COLOR_DISCONNECTED = (45, 45, 45, 220)

# EN: GIF frames are cached because the tray refreshes every few seconds.
# ES: Los frames del GIF se cachean porque la bandeja se refresca cada pocos segundos.
_gif_cache: tuple[list[Image.Image], list[int]] | None = None


def _load_gif() -> tuple[list[Image.Image], list[int]]:
    global _gif_cache
    if _gif_cache is not None:
        return _gif_cache
    if not CLAUDE_GIF.exists():
        _gif_cache = ([], [])
        return _gif_cache
    frames: list[Image.Image] = []
    durations: list[int] = []
    try:
        with Image.open(CLAUDE_GIF) as gif:
            while True:
                frames.append(_fit_frame(gif.convert("RGBA")))
                durations.append(max(gif.info.get("duration", 100), 20))
                gif.seek(gif.tell() + 1)
    except EOFError:
        pass
    except OSError:
        frames, durations = [], []
    _gif_cache = (frames, durations)
    return _gif_cache


def _fit_frame(frame: Image.Image) -> Image.Image:
    bbox = frame.getbbox()
    if bbox:
        frame = frame.crop(bbox)
    scaled_size = int(SIZE * GIF_SCALE)
    frame.thumbnail((scaled_size, scaled_size), Image.LANCZOS)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    x = (SIZE - frame.width) // 2
    y = (SIZE - frame.height) // 2
    img.alpha_composite(frame, (x, y))
    return img


def _get_font(size: int) -> ImageFont.ImageFont:
    for name in ("arialbd.ttf", "arial.ttf", "segoeui.ttf", "calibri.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _draw_status_dot(draw: ImageDraw.Draw, claude: dict | None):
    r = 4
    margin = 6

    cx = margin + r + 1
    cy = SIZE - margin - r - 1

    _dot(draw, cx, cy, _status_color(claude))


def _status_color(claude: dict | None) -> tuple[int, int, int, int]:
    if not claude:
        return COLOR_DISCONNECTED
    if claude.get("working"):
        return COLOR_WORKING
    if claude.get("connected"):
        return COLOR_CONNECTED
    return COLOR_DISCONNECTED


def _dot(draw: ImageDraw.Draw, cx: int, cy: int, color: tuple[int, int, int, int]):
    r = 4
    draw.ellipse(
        [cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1],
        fill=(0, 0, 0, 190),
    )
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)


def generate_icon(claude: dict, claude_label: str = "0") -> Image.Image:
    """Static icon — used when Claude is idle or GIF unavailable."""
    active = claude["active"] if claude else False

    frames, _ = _load_gif()

    if frames:
        img = frames[0].copy()
    else:
        img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        bg = COLOR_ACTIVE_BG if active else COLOR_INACTIVE_BG
        draw_bg = ImageDraw.Draw(img)
        draw_bg.rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=10, fill=bg)

        font_label = _get_font(18)
        label = "CC"
        bbox = draw_bg.textbbox((0, 0), label, font=font_label)
        lw, lh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw_bg.text(((SIZE - lw) // 2, 8), label, fill=COLOR_TEXT, font=font_label)

        font_pct = _get_font(20)
        bbox2 = draw_bg.textbbox((0, 0), claude_label, font=font_pct)
        font_size = getattr(font_pct, "size", 20)
        while bbox2[2] - bbox2[0] > SIZE - 8 and font_size > 10:
            font_size -= 1
            font_pct = _get_font(font_size)
            bbox2 = draw_bg.textbbox((0, 0), claude_label, font=font_pct)
        pw = bbox2[2] - bbox2[0]
        draw_bg.text(
            ((SIZE - pw) // 2, 8 + lh + 4),
            claude_label,
            fill=COLOR_TEXT,
            font=font_pct,
        )

    draw = ImageDraw.Draw(img)
    _draw_status_dot(draw, claude)
    return img


def get_animation_frames(claude: dict) -> tuple[list[Image.Image], list[int]]:
    """Pre-render all GIF frames with Claude status overlay."""
    raw_frames, durations = _load_gif()
    if not raw_frames:
        return [], []
    result = []
    for raw in raw_frames:
        img = raw.copy()
        _draw_status_dot(ImageDraw.Draw(img), claude)
        result.append(img)
    return result, durations
