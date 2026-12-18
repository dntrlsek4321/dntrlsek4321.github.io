#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate assets/og-cover.png (1200x630) for social sharing cards."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "og-cover.png"
SANS = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
SERIF = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf"

W, H = 1200, 630
BG = "#f5f0e6"
INK = "#1e1b16"
INK2 = "#4a443a"
ACCENT = "#1f5b4f"
ACCENT2 = "#2e7d6b"
GOLD = "#c2923f"
CREAM = "#f3eee1"


def font(path, size):
    return ImageFont.truetype(path, size)


def text(draw, xy, s, f, fill, stroke=0):
    draw.text(xy, s, font=f, fill=fill, stroke_width=stroke, stroke_fill=fill)


def main():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # subtle grid lines
    for y in range(0, H, 48):
        d.line([(0, y), (W, y)], fill="#e7dfd0", width=1)
    for x in range(0, W, 48):
        d.line([(x, 0), (x, H)], fill="#e7dfd0", width=1)

    # right decorative panel
    d.rounded_rectangle([(812, 54), (1146, 576)], radius=36, fill=ACCENT)
    d.ellipse([(846, 90), (1112, 356)], outline="#3d7a6c", width=2)
    d.ellipse([(886, 130), (1072, 316)], outline="#3d7a6c", width=2)
    # crescent
    d.ellipse([(930, 168), (1036, 274)], fill=CREAM)
    d.ellipse([(958, 156), (1058, 256)], fill=ACCENT)
    # level line + bubble
    d.line([(858, 410), (1100, 410)], fill=CREAM, width=6)
    d.ellipse([(952, 396), (980, 424)], fill=GOLD)

    # left copy
    text(d, (70, 70), "SLEEP & SPACE LAB  ·  경기 북부 수면·공간환경 연구소", font(SANS, 22), ACCENT, stroke=0)
    d.line([(70, 112), (186, 112)], fill=ACCENT, width=4)

    text(d, (66, 140), "박상면의", font(SERIF, 76), INK, stroke=2)
    text(d, (66, 232), "수면·공간환경", font(SERIF, 112), INK, stroke=3)
    text(d, (66, 362), "연구소", font(SERIF, 112), ACCENT, stroke=3)

    text(d, (72, 498), "습도 · 전자파 · 수평 · 프레임 · 슬립테크 인사이트", font(SANS, 27), INK2)

    # metric chips
    chips = ["프레임 수평 ±0.5°", "습도 45~55%", "온도 20~22℃", "전자파 30cm+"]
    x = 70
    for c in chips:
        f = font(SANS, 20)
        tw = d.textbbox((0, 0), c, font=f)[2]
        d.rounded_rectangle([(x, 552), (x + tw + 30, 596)], radius=22, fill="#ffffff", outline="#d9cfbd", width=2)
        text(d, (x + 15, 558), c, f, INK)
        x += tw + 42

    d.text((844, 528), "dntrlsek4321.github.io", font=font(SANS, 18), fill=CREAM)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    print("saved", OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
