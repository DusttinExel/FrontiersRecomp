#!/usr/bin/env python3
"""Generate PlayStation virtual gamepad overlay atlases (*_ps_{phone,tablet}.png)
from the existing *_xbox_{phone,tablet}.png atlases and *_theme.tsv sprite rects."""
from __future__ import annotations

import os
import statistics
import sys
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[4]
THEMES_DIR = ROOT / "nxnative/dm/android/themes/sxsg"

SETS = ("shadow_standard", "shadow_classic", "sonic_standard", "sonic_classic")
LAYOUTS = ("phone", "tablet")

FACE_MAP = {
    "x": "triangle",
    "y": "square",
    "a": "circle",
    "b": "cross",
}

SHOULDER_MAP = {
    "l": "L1",
    "r": "R1",
    "zl": "L2",
    "zr": "R2",
}

FONT_CANDIDATES = (
    "/system/fonts/SourceSansPro-Bold.ttf",
    "/system/fonts/DroidSans-Bold.ttf",
    "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/system/fonts/RobotoStatic-Bold.ttf",
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/Roboto-Regular.ttf",
)


def load_font(size_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            return ImageFont.truetype(path, max(8, size_px))
    return ImageFont.load_default()


def parse_sprites(tsv_path: Path, layout: str) -> dict[tuple[str, str], tuple[int, int, int, int]]:
    out: dict[tuple[str, str], tuple[int, int, int, int]] = {}
    for line in tsv_path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 11 or parts[0] != "sprite" or parts[1] != layout:
            continue
        ctl, state = parts[2], parts[4]
        if state not in ("idle", "held"):
            continue
        if ctl in FACE_MAP or ctl in SHOULDER_MAP:
            out[(ctl, state)] = (int(float(parts[5])), int(float(parts[6])), int(float(parts[7])), int(float(parts[8])))
    return out


def draw_ps_symbol(kind: str, size: int) -> Image.Image:
    ss = 4
    s = size * ss
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = s / 2.0
    white = (255, 255, 255, 255)
    sw = max(2, int(round(s * 0.14)))
    r = s * 0.34
    if kind == "cross":
        d.line((cx - r, cy - r, cx + r, cy + r), fill=white, width=sw)
        d.line((cx - r, cy + r, cx + r, cy - r), fill=white, width=sw)
    elif kind == "circle":
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=white, width=sw)
    elif kind == "square":
        r_sq = r * 0.90
        d.rectangle((cx - r_sq, cy - r_sq, cx + r_sq, cy + r_sq), outline=white, width=sw)
    elif kind == "triangle":
        r_tr = r * 1.02
        pts = [
            (cx, cy - r_tr),
            (cx - r_tr * 0.90, cy + r_tr * 0.66),
            (cx + r_tr * 0.90, cy + r_tr * 0.66),
        ]
        d.polygon(pts, outline=white, width=sw)
        vr = sw * 0.45
        for px, py in pts:
            d.ellipse((px - vr, py - vr, px + vr, py + vr), fill=white)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def patch_face_badge(img: Image.Image, rect: tuple[int, int, int, int], ps_kind: str) -> None:
    x, y, w, h = rect
    qx0 = x + int(w * 0.62)
    qy0 = y
    qx1 = x + w
    qy1 = y + int(h * 0.38)
    px = img.load()

    def is_badge_px(c: int, r_idx: int) -> bool:
        r, g, b, a = px[c, r_idx]
        return a > 200 and (max(r, g, b) - min(r, g, b)) > 60

    # Find connected components of saturated pixels in top-right quadrant; pick the badge component
    visited = set()
    best_comp: list[tuple[int, int]] = []
    for py in range(qy0, qy1):
        for px_i in range(qx0, qx1):
            if (px_i, py) in visited or not is_badge_px(px_i, py):
                continue
            comp: list[tuple[int, int]] = []
            q = deque([(px_i, py)])
            visited.add((px_i, py))
            while q:
                cx_i, cy_i = q.popleft()
                comp.append((cx_i, cy_i))
                for nx, ny in ((cx_i - 1, cy_i), (cx_i + 1, cy_i), (cx_i, cy_i - 1), (cx_i, cy_i + 1)):
                    if qx0 <= nx < qx1 and qy0 <= ny < qy1 and (nx, ny) not in visited and is_badge_px(nx, ny):
                        visited.add((nx, ny))
                        q.append((nx, ny))
            if len(comp) > len(best_comp):
                best_comp = comp

    if not best_comp:
        return

    bx0 = min(p[0] for p in best_comp)
    by0 = min(p[1] for p in best_comp)
    bx1 = max(p[0] for p in best_comp)
    by1 = max(p[1] for p in best_comp)
    cx = (bx0 + bx1) / 2.0
    cy = (by0 + by1) / 2.0
    rad = min(bx1 - bx0, by1 - by0) / 2.0
    rs = [px[p[0], p[1]][0] for p in best_comp]
    gs = [px[p[0], p[1]][1] for p in best_comp]
    bs = [px[p[0], p[1]][2] for p in best_comp]
    fill = (int(statistics.median(rs)), int(statistics.median(gs)), int(statistics.median(bs)), 255)

    draw = ImageDraw.Draw(img)
    ir = rad * 0.72
    draw.ellipse((cx - ir, cy - ir, cx + ir, cy + ir), fill=fill)

    sym_sz = max(12, int(round(rad * 1.32)))
    sym = draw_ps_symbol(ps_kind, sym_sz)
    img.alpha_composite(sym, (int(round(cx - sym_sz / 2.0)), int(round(cy - sym_sz / 2.0))))


def patch_shoulder_label(img: Image.Image, rect: tuple[int, int, int, int], label: str) -> None:
    x, y, w, h = rect
    px = img.load()
    # The vertical divider '|' is a thin colored vertical line in [0.28w .. 0.44w]
    # with dark interior pixels on both sides (unlike letters L/B/T).
    div_x0 = x + int(w * 0.28)
    div_x1 = x + int(w * 0.44)
    scan_y0 = y + int(h * 0.24)
    scan_y1 = y + int(h * 0.76)

    best_col = x + int(w * 0.34)
    best_score = 0
    for col in range(div_x0, div_x1):
        run = 0
        max_run = 0
        for row in range(scan_y0, scan_y1):
            r, g, b, a = px[col, row]
            chroma = max(r, g, b) - min(r, g, b)
            if a > 180 and chroma > 35:
                run += 1
                if run > max_run:
                    max_run = run
            else:
                run = 0
        # Divider has dark space on its left and right at mid-height
        mid_y = y + h // 2
        left_dark = max(px[max(x, col - 4), mid_y][:3]) < 95
        right_dark = max(px[min(x + w - 1, col + 4), mid_y][:3]) < 95
        score = max_run + (20 if (left_dark and right_dark) else 0)
        if score > best_score:
            best_score = score
            best_col = col

    # Sample interior dark background just right of the divider
    bg_r, bg_g, bg_b = [], [], []
    sx0 = min(x + w - 4, best_col + 4)
    sx1 = min(x + w - 2, best_col + 10)
    for row in range(y + int(h * 0.32), y + int(h * 0.68)):
        for col in range(sx0, sx1):
            r, g, b, a = px[col, row]
            if a > 220 and max(r, g, b) < 90:
                bg_r.append(r)
                bg_g.append(g)
                bg_b.append(b)
    if not bg_r:
        bg_fill = (42, 46, 56, 255)
    else:
        bg_fill = (int(statistics.median(bg_r)), int(statistics.median(bg_g)), int(statistics.median(bg_b)), 255)

    # Find bounding box of existing bright LB/RB/LT/RT text inside the dark interior left of divider
    tx0, ty0, tx1, ty1 = x + w, y + h, x, y
    ly0 = y + int(h * 0.29)
    ly1 = y + int(h * 0.71)
    lx0 = x + int(w * 0.11)
    lx1 = max(lx0 + 4, best_col - 2)
    found = False
    for row in range(ly0, ly1):
        for col in range(lx0, lx1):
            r, g, b, a = px[col, row]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if a > 180 and lum > 105:
                found = True
                if col < tx0: tx0 = col
                if row < ty0: ty0 = row
                if col > tx1: tx1 = col
                if row > ty1: ty1 = row
    if not found:
        return

    # Erase only opaque interior pixels around the old text bbox (never touch bevel/border)
    ex0 = max(lx0, tx0 - 2)
    ey0 = max(ly0, ty0 - 2)
    ex1 = min(best_col - 2, tx1 + 2)
    ey1 = min(ly1, ty1 + 2)
    for row in range(ey0, ey1 + 1):
        for col in range(ex0, ex1 + 1):
            r, g, b, a = px[col, row]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            chroma = max(r, g, b) - min(r, g, b)
            if a > 180 and (lum > 70 or max(r, g, b) < 95) and (chroma < 85 or lum > 110):
                px[col, row] = bg_fill

    target_h = max(10, ty1 - ty0 + 1)
    cx = (ex0 + ex1) / 2.0
    cy = (ty0 + ty1) / 2.0

    ss = 4
    box_w = max(8, ex1 - ex0 + 1)
    box_h = max(8, ey1 - ey0 + 1)
    avail_w = max(4, box_w - 6)
    avail_h = max(4, box_h - 4)
    tmp = Image.new("RGBA", (box_w * ss, box_h * ss), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    font = load_font(int(round(min(target_h, avail_h) * ss * 1.05)))
    bb = td.textbbox((0, 0), label, font=font)
    tw = bb[2] - bb[0]
    th = bb[3] - bb[1]
    if tw > avail_w * ss or th > avail_h * ss:
        scale = min((avail_w * ss) / max(1, tw), (avail_h * ss) / max(1, th))
        font = load_font(int(round(min(target_h, avail_h) * ss * 1.05 * scale)))
        bb = td.textbbox((0, 0), label, font=font)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
    lcx = (cx - ex0) * ss
    lcy = (cy - ey0) * ss
    td.text((lcx - tw / 2.0 - bb[0], lcy - th / 2.0 - bb[1]), label, font=font, fill=(255, 255, 255, 255))
    down = tmp.resize((box_w, box_h), Image.Resampling.LANCZOS)
    img.alpha_composite(down, (ex0, ey0))


def main() -> int:
    for s in SETS:
        tsv = THEMES_DIR / f"{s}_theme.tsv"
        for lay in LAYOUTS:
            src = THEMES_DIR / f"{s}_xbox_{lay}.png"
            dst = THEMES_DIR / f"{s}_ps_{lay}.png"
            sprites = parse_sprites(tsv, lay)
            img = Image.open(src).convert("RGBA")
            for (ctl, state), rect in sprites.items():
                if ctl in FACE_MAP:
                    patch_face_badge(img, rect, FACE_MAP[ctl])
                elif ctl in SHOULDER_MAP:
                    patch_shoulder_label(img, rect, SHOULDER_MAP[ctl])
            img.save(dst)
            print(f"Wrote {dst.name} ({img.size[0]}x{img.size[1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
