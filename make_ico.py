"""Generate app.ico for PyInstaller and Inno Setup."""

from pathlib import Path

from PIL import Image, ImageDraw

SIZES = [256, 128, 64, 48, 32, 16]
OUTPUT_FILE = Path(__file__).with_name("app.ico")


def _make_frame(s: int) -> Image.Image:
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    r = max(s // 8, 2)
    draw.rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=(220, 100, 30, 255))
    dot_r = max(s // 10, 2)
    cx = s - dot_r - max(s // 10, 2)
    cy = s - dot_r - max(s // 10, 2)
    # EN: Keep the generated installer icon visually aligned with the tray status dot.
    # ES: Mantiene el icono del instalador alineado visualmente con el punto de estado.
    draw.ellipse(
        [cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r],
        fill=(70, 220, 110, 255),
    )
    return img


if __name__ == "__main__":
    imgs = [_make_frame(s) for s in SIZES]
    imgs[0].save(
        OUTPUT_FILE,
        format="ICO",
        sizes=[(s, s) for s in SIZES],
        append_images=imgs[1:],
    )
    print(f"{OUTPUT_FILE.name} generated")
