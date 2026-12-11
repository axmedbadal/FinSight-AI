#!/usr/bin/env python3
"""Generate the 1280x640 GitHub social preview card.

Run from the repository root:

    python scripts/make_social_preview.py

Output: docs/social-preview.png

The card mirrors docs/banner.svg (same palette and copy) but is rasterised so
GitHub can use it as the repository social preview. Upload it under
Settings -> General -> Social preview.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1280, 640
ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "social-preview.png"

BG_TOP = (7, 11, 22)
BG_BOTTOM = (22, 31, 61)
CYAN = (34, 211, 238)
PURPLE = (167, 139, 250)
INDIGO = (129, 140, 248)
WHITE = (248, 250, 252)
SLATE = (203, 213, 225)
MUTED = (148, 163, 184)
DIM = (100, 116, 139)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        Path("C:/Windows/Fonts") / name,
        Path("/usr/share/fonts/truetype/dejavu") / name,
        Path("/System/Library/Fonts") / name,
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _background() -> Image.Image:
    # Small gradient upscaled for smooth banding-free output.
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            t = (x / 63 * 0.35) + (y / 63 * 0.65)
            px[x, y] = _lerp(BG_TOP, BG_BOTTOM, min(1.0, t))
    image = small.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR).convert("RGBA")

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Radial glow behind the title.
    glow = Image.new("L", image.size, 0)
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((140, 40, 1140, 520), fill=60)
    glow = glow.filter(__import__("PIL.ImageFilter", fromlist=["ImageFilter"]).GaussianBlur(90))
    overlay.paste(Image.new("RGBA", image.size, CYAN + (0,)), (0, 0), glow)

    # Grid.
    for x in range(0, WIDTH, 40):
        draw.line((x, 0, x, HEIGHT), fill=(255, 255, 255, 10), width=1)
    for y in range(0, HEIGHT, 40):
        draw.line((0, y, WIDTH, y), fill=(255, 255, 255, 10), width=1)

    return Image.alpha_composite(image, overlay)


def _price_line(image: Image.Image) -> None:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    base = [
        (0, 560), (110, 540), (220, 550), (330, 520), (440, 532),
        (550, 505), (660, 516), (770, 492), (880, 504), (990, 480),
        (1100, 492), (1200, 466), (1280, 472),
    ]
    draw.polygon(base + [(1280, HEIGHT), (0, HEIGHT)], fill=CYAN + (42,))

    for (x1, y1), (x2, y2) in zip(base, base[1:]):
        t = x1 / WIDTH
        color = _lerp(CYAN, PURPLE, t)
        draw.line((x1, y1, x2, y2), fill=color + (235,), width=4)

    image.alpha_composite(overlay)


def _centered(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill) -> None:
    width = draw.textlength(text, font=font)
    draw.text(((WIDTH - width) / 2, y), text, font=font, fill=fill)


def main() -> int:
    image = _background()
    _price_line(image)
    draw = ImageDraw.Draw(image)

    # Top pill.
    pill_text = "OPEN SOURCE  ·  PAPER-TRADING RESEARCH"
    pill_font = _font("segoeuib.ttf", 19)
    pill_w = draw.textlength(pill_text, font=pill_font)
    left = (WIDTH - pill_w) / 2 - 28
    draw.rounded_rectangle(
        (left, 64, WIDTH - left, 112), radius=24,
        fill=(11, 18, 36, 200), outline=CYAN + (255,), width=2,
    )
    draw.text(((WIDTH - pill_w) / 2, 76), pill_text, font=pill_font, fill=(103, 232, 249))

    # Title.
    title_font = _font("segoeuib.ttf", 104)
    title = "FinSight AI"
    total = draw.textlength(title, font=title_font)
    start = (WIDTH - total) / 2
    draw.text((start, 170), "FinSight ", font=title_font, fill=WHITE)
    ai_start = start + draw.textlength("FinSight ", font=title_font)
    draw.text((ai_start, 170), "AI", font=title_font, fill=(103, 232, 249))

    # Subtitle.
    _centered(
        draw,
        "A council of 15 expert agents for crypto trading research",
        318, _font("segoeui.ttf", 32), SLATE,
    )
    _centered(
        draw,
        "Python  ·  ML ensemble  ·  signal integrity gate  ·  Kelly sizing  ·  TimescaleDB  ·  live dashboard",
        378, _font("segoeui.ttf", 21), MUTED,
    )

    # Bottom policy line and repo URL.
    _centered(draw, "paper trading only — no real orders", 596, _font("segoeui.ttf", 20), MUTED)
    _centered(draw, "github.com/axmedbadal/FinSight-AI", 470, _font("segoeuib.ttf", 22), INDIGO)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(OUTPUT, format="PNG", optimize=True)
    print(f"wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes, {WIDTH}x{HEIGHT})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
