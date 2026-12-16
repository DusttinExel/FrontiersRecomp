#!/usr/bin/env python3
"""Redraw the SXSG touch pad atlases with Sonic & Shadow game HUD styling while preserving control geometry."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math, shutil

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / 'nxnative/dm/android/themes/ergo/theme.tsv'
OUT = ROOT / 'nxnative/dm/android/themes/sxsg'
FONT_PATHS = [
    '/system/fonts/Roboto-Bold.ttf',
    '/system/fonts/NotoSans-Bold.ttf',
    '/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
]
FONT_PATH = next((p for p in FONT_PATHS if Path(p).exists()), None)

PALETTES = {
    'sonic': {
        'edge': (64, 214, 255),
        'hot': (255, 212, 56),      # Iconic Sonic Gold Ring accent
        'boost': (30, 168, 255),
        'bright': (226, 250, 255),
        'dark': (9, 24, 50),
        'face': (14, 45, 88),
        'hi': (32, 92, 164),
    },
    'shadow': {
        'edge': (246, 42, 74),
        'hot': (255, 174, 38),      # Chaos Gold / Limiter Ring accent
        'boost': (218, 28, 56),     # Chaos Crimson
        'bright': (255, 232, 224),
        'dark': (15, 14, 19),       # Obsidian carbon
        'face': (34, 20, 27),
        'hi': (72, 26, 38),
    },
}

def rgba(c, a): return (*c, max(0, min(255, int(a))))
def font(size):
    try: return ImageFont.truetype(FONT_PATH, max(8, int(size))) if FONT_PATH else ImageFont.load_default()
    except OSError: return ImageFont.load_default()

def rounded(draw, box, radius, fill, outline, width):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)

def octagon(cx, cy, rx, ry, cut=.26, rotate=0):
    pts = []
    for i in range(8):
        ang = math.radians(rotate + i * 45)
        pts.append((cx + math.cos(ang) * rx, cy + math.sin(ang) * ry))
    return pts

def shape_fill(draw, character, box, fill, outline, width, inner_hi=None):
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if character == 'shadow':
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        draw.polygon(octagon(cx, cy, rx, ry, rotate=22.5), fill=outline)
        if rx > width and ry > width:
            draw.polygon(octagon(cx, cy, rx - width, ry - width, rotate=22.5), fill=fill)
        if inner_hi and rx > width * 2.4 and ry > width * 2.4:
            draw.polygon(octagon(cx, cy, rx * 0.82, ry * 0.82, rotate=22.5), outline=inner_hi)
    else:
        draw.ellipse(box, fill=fill, outline=outline, width=width)
        if inner_hi and (x1 - x0) > width * 4:
            ins = width * 1.4
            draw.arc((x0 + ins, y0 + ins, x1 - ins, y1 - ins), 205, 335, fill=inner_hi, width=max(1, width // 2))

def facet_emblem(d, cx, cy, r, color, bright, classic):
    if classic:
        p = [(cx, cy - r * .64), (cx + r * .24, cy - r * .25), (cx + r * .64, cy), (cx + r * .24, cy + r * .25),
             (cx, cy + r * .64), (cx - r * .24, cy + r * .25), (cx - r * .64, cy), (cx - r * .24, cy - r * .25)]
        d.polygon(p, fill=color)
        d.polygon([(cx, cy - r * .27), (cx + r * .13, cy), (cx, cy + r * .27), (cx - r * .13, cy)], fill=bright)
    else:
        # Subtle Shadow crimson wing / spear crest behind the glyph
        d.polygon([(cx + r * .62, cy - r * .58), (cx + r * .10, cy + r * .08), (cx - r * .05, cy - r * .04),
                   (cx - r * .62, cy + r * .58), (cx - r * .22, cy - r * .14), (cx - r * .36, cy - r * .48)], fill=color)

def action_for(character, ctl, scheme='standard'):
    if scheme == 'classic' and ctl == 'y': return 'BOOST'
    if character == 'sonic': return {'a': 'CROUCH', 'b': 'JUMP', 'x': 'SKILL', 'y': 'JUMP'}.get(ctl, '')
    return {'a': 'CROUCH', 'b': 'JUMP', 'x': 'SPEAR', 'y': 'HOMING'}.get(ctl, '')

def draw_action_icon(d, character, ctl, cx, cy, size, pal, color, scheme='standard'):
    r = size * .42; w = max(2, int(size * .10)); label = action_for(character, ctl, scheme)
    if scheme == 'classic':
        if label == 'BOOST':
            d.polygon([(cx - r * .10, cy - r * .82), (cx - r * .61, cy - r * .02), (cx - r * .16, cy - r * .02),
                       (cx - r * .28, cy + r * .76), (cx + r * .60, cy - r * .27), (cx + r * .12, cy - r * .27),
                       (cx + r * .28, cy - r * .82)], fill=color)
        elif label in ('JUMP', 'HOMING'):
            d.polygon([(cx, cy - r * .78), (cx - r * .58, cy - r * .08), (cx - r * .23, cy - r * .08),
                       (cx - r * .23, cy + r * .54), (cx + r * .23, cy + r * .54), (cx + r * .23, cy - r * .08),
                       (cx + r * .58, cy - r * .08)], fill=color)
            d.line((cx - r * .82, cy + r * .70, cx + r * .82, cy + r * .70), fill=rgba(pal['bright'], 230), width=max(1, w // 2))
        elif label == 'CROUCH':
            d.rectangle((cx - r * .55, cy - r * .30, cx + r * .55, cy + r * .36), outline=color, width=w)
            d.line((cx - r * .67, cy + r * .52, cx, cy + r * .52, cx + r * .67, cy + r * .52), fill=rgba(pal['bright'], 230), width=max(1, w // 2), joint='curve')
        elif label == 'SKILL':
            d.polygon([(cx, cy - r * .78), (cx + r * .20, cy - r * .20), (cx + r * .78, cy), (cx + r * .20, cy + r * .20),
                       (cx, cy + r * .78), (cx - r * .20, cy + r * .20), (cx - r * .78, cy), (cx - r * .20, cy - r * .20)], fill=color)
            d.rectangle((cx - r * .13, cy - r * .13, cx + r * .13, cy + r * .13), fill=rgba(pal['bright'], 245))
        elif label == 'SPEAR':
            d.polygon([(cx + r * .80, cy - r * .68), (cx + r * .36, cy + r * .18), (cx + r * .12, cy - r * .02),
                       (cx - r * .72, cy + r * .58), (cx - r * .28, cy - r * .30), (cx - r * .50, cy - r * .64)], fill=color)
            d.line((cx - r * .68, cy + r * .70, cx + r * .62, cy - r * .68), fill=rgba(pal['bright'], 230), width=max(1, w // 2))
        return
    if label == 'CROUCH':
        d.line((cx - r * .7, cy - r * .10, cx, cy + r * .55, cx + r * .7, cy - r * .10), fill=color, width=w, joint='curve')
        d.line((cx - r * .7, cy + r * .58, cx + r * .7, cy + r * .58), fill=rgba(pal['hot'], 230), width=max(1, w // 2))
    elif label == 'JUMP':
        d.polygon([(cx, cy - r * .72), (cx - r * .55, cy - r * .02), (cx - r * .20, cy - r * .02),
                   (cx - r * .20, cy + r * .52), (cx + r * .20, cy + r * .52), (cx + r * .20, cy - r * .02),
                   (cx + r * .55, cy - r * .02)], fill=color)
        d.arc((cx - r * .88, cy - r * .04, cx + r * .88, cy + r * .82), 205, 335, fill=rgba(pal['hot'], 235), width=max(1, w // 2))
        if character == 'sonic':
            d.ellipse((cx - r * .92, cy - r * .92, cx + r * .92, cy + r * .92), outline=rgba(pal['bright'], 165), width=max(1, w // 3))
    elif label == 'SKILL':
        pts = [(cx, cy - r * .76), (cx + r * .22, cy - r * .22), (cx + r * .76, cy), (cx + r * .22, cy + r * .22),
               (cx, cy + r * .76), (cx - r * .22, cy + r * .22), (cx - r * .76, cy), (cx - r * .22, cy - r * .22)]
        d.polygon(pts, fill=color)
        d.ellipse((cx - r * .22, cy - r * .22, cx + r * .22, cy + r * .22), fill=rgba(pal['hot'], 245))
    elif label == 'SPEAR':
        pts = [(cx + r * .78, cy - r * .72), (cx + r * .18, cy + r * .08), (cx - r * .04, cy - r * .04),
               (cx - r * .76, cy + r * .54), (cx - r * .36, cy - r * .22), (cx - r * .54, cy - r * .55)]
        d.polygon(pts, fill=color)
        d.line((cx - r * .80, cy + r * .68, cx + r * .56, cy - r * .64), fill=rgba(pal['hot'], 235), width=max(1, w // 2))
    elif label == 'HOMING':
        d.ellipse((cx - r * .56, cy - r * .56, cx + r * .56, cy + r * .56), outline=color, width=w)
        d.ellipse((cx - r * .18, cy - r * .18, cx + r * .18, cy + r * .18), fill=rgba(pal['hot'], 250))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            d.line((cx + dx * r * .68, cy + dy * r * .68, cx + dx * r * .96, cy + dy * r * .96), fill=rgba(pal['bright'], 235), width=max(1, w // 2))

def label_text(d, text, cx, cy, size, fill):
    f = font(max(8, int(size))); box = d.textbbox((0, 0), text, font=f); tw = box[2] - box[0]; th = box[3] - box[1]
    d.text((cx - tw / 2, cy - th / 2 - box[1]), text, font=f, fill=fill)

def make_sprite(w, h, ctl, part, state, direction, character, pal, scheme='standard', xbox=False):
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    held = state == 'held'; scale = min(w, h); cx = w / 2; cy = h / 2
    edge = pal['bright'] if held else pal['edge']
    hot = pal['hot']; boost = pal['boost']; dark = pal['dark']; face = pal['hi'] if held else pal['face']
    alpha = 242 if held else 212

    if ctl in ('a', 'b', 'x', 'y'):
        r = scale * .43
        if held:
            shape_fill(d, character, (cx - r * 1.03, cy - r * 1.03, cx + r * 1.03, cy + r * 1.03),
                       rgba(hot, 65), rgba(hot, 220), max(2, int(scale * .03)))
        shape_fill(d, character, (cx - r, cy - r, cx + r, cy + r),
                   rgba(face, alpha), rgba(edge, 250), max(2, int(scale * .045)),
                   inner_hi=rgba(pal['bright'], 125))
        if scheme == 'classic':
            if character == 'sonic':
                d.ellipse((cx - r * .82, cy - r * .82, cx + r * .82, cy + r * .82), outline=rgba(hot, 245), width=max(2, int(scale * .05)))
                d.ellipse((cx - r * .64, cy - r * .64, cx + r * .64, cy + r * .64), outline=rgba(edge, 220), width=max(1, int(scale * .022)))
            else:
                inner = octagon(cx, cy, r * .80, r * .80, rotate=22.5)
                d.line(inner + [inner[0]], fill=rgba(hot, 245), width=max(2, int(scale * .05)), joint='curve')
                inner2 = octagon(cx, cy, r * .66, r * .66, rotate=22.5)
                d.line(inner2 + [inner2[0]], fill=rgba(boost, 220), width=max(1, int(scale * .022)), joint='curve')
        elif character == 'sonic':
            # Dual HUD rings: subtle gold ring rim + cobalt speed arc
            d.ellipse((cx - r * .84, cy - r * .84, cx + r * .84, cy + r * .84), outline=rgba(hot, 225 if held else 175), width=max(2, int(scale * .032)))
            d.arc((cx - r * .73, cy - r * .73, cx + r * .73, cy + r * .73), 205, 345, fill=rgba(pal['bright'], 215), width=max(2, int(scale * .025)))
        else:
            inner = octagon(cx, cy, r * .78, r * .78, rotate=22.5)
            d.polygon(inner, fill=rgba(dark, 225), outline=rgba(hot, 225 if held else 170))
            facet_emblem(d, cx, cy - scale * .02, scale * .24, rgba(boost, 110 if not held else 170), rgba(hot, 230), False)

        draw_action_icon(d, character, ctl, cx, cy - scale * .04, scale * .34, pal, rgba(pal['bright'] if held else edge, 255), scheme)
        badge = scale * .148; bx = cx + r * .67; by = cy - r * .67
        d.ellipse((bx - badge, by - badge, bx + badge, by + badge),
                  fill=rgba(boost, 245), outline=rgba(hot, 245), width=max(1, int(scale * .018)))
        badge_label = {'a': 'B', 'b': 'A', 'x': 'Y', 'y': 'X'}[ctl] if xbox else ctl.upper()
        label_text(d, badge_label, bx, by, scale * .17, rgba((255, 255, 255), 255))

    elif ctl.startswith('stick'):
        r = scale * .44
        if part == 'knob' or state == 'knob':
            shape_fill(d, character, (cx - r, cy - r, cx + r, cy + r),
                       rgba(face, 240), rgba(edge, 250), max(2, int(scale * .055)), inner_hi=rgba(pal['bright'], 110))
            if character == 'sonic':
                ir = r * .70
                d.ellipse((cx - ir, cy - ir, cx + ir, cy + ir), outline=rgba(hot, 235), width=max(2, int(scale * .04)))
                d.ellipse((cx - scale * .09, cy - scale * .09, cx + scale * .09, cy + scale * .09), fill=rgba(pal['bright'], 245))
            else:
                inner = octagon(cx, cy, r * .68, r * .68, rotate=22.5)
                d.line(inner + [inner[0], inner[1]], fill=rgba(hot, 230), width=max(2, int(scale * .035)), joint='curve')
                d.ellipse((cx - scale * .09, cy - scale * .09, cx + scale * .09, cy + scale * .09), fill=rgba(hot, 245))
        else:
            shape_fill(d, character, (cx - r, cy - r, cx + r, cy + r),
                       rgba(dark, 110 if not held else 165), rgba(edge, 230), max(2, int(scale * .035)))
            if character == 'sonic':
                d.arc((cx - r * .82, cy - r * .82, cx + r * .82, cy + r * .82), 195, 345, fill=rgba(hot, 235), width=max(2, int(scale * .035)))
                d.arc((cx - r * .82, cy - r * .82, cx + r * .82, cy + r * .82), 15, 165, fill=rgba(pal['bright'], 200), width=max(1, int(scale * .02)))
            else:
                outer = octagon(cx, cy, r * .80, r * .80, rotate=22.5)
                inner = octagon(cx, cy, r * .60, r * .60, rotate=22.5)
                d.line(outer + [outer[0], outer[1]], fill=rgba(hot, 220), width=max(2, int(scale * .03)), joint='curve')
                d.line(inner + [inner[0], inner[1]], fill=rgba(edge, 185), width=max(1, int(scale * .018)), joint='curve')
                for deg in range(0, 360, 90):
                    ang = math.radians(deg); x = cx + math.cos(ang) * r * .94; y = cy + math.sin(ang) * r * .94
                    d.polygon([(x, y),
                               (x - math.cos(ang) * scale * .09 - math.sin(ang) * scale * .032, y - math.sin(ang) * scale * .09 + math.cos(ang) * scale * .032),
                               (x - math.cos(ang) * scale * .09 + math.sin(ang) * scale * .032, y - math.sin(ang) * scale * .09 - math.cos(ang) * scale * .032)],
                              fill=rgba(hot, 230))

    elif ctl == 'dpad':
        pad = scale * .40
        shape_fill(d, character, (cx - pad / 2, cy - pad / 2, cx + pad / 2, cy + pad / 2),
                   rgba(face if held else dark, alpha), rgba(edge, 240), max(2, int(scale * .03)),
                   inner_hi=rgba(hot, 150))
        vectors = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}
        vx, vy = vectors.get(direction, (0, -1)); perp = (-vy, vx)
        tip = (cx + vx * scale * .30, cy + vy * scale * .30)
        base = (cx - vx * scale * .10, cy - vy * scale * .10)
        half = scale * .145
        pts = [tip, (base[0] + perp[0] * half, base[1] + perp[1] * half),
               (cx + vx * scale * .07, cy + vy * scale * .07),
               (base[0] - perp[0] * half, base[1] - perp[1] * half)]
        d.polygon(pts, fill=rgba(hot if held else pal['bright'], 250), outline=rgba(edge, 220))

    elif ctl in ('zl', 'zr', 'l', 'r'):
        inset = scale * .055; box = (inset, inset, w - inset, h - inset)
        shape_fill(d, character, box, rgba(face if held else dark, alpha), rgba(edge, 245), max(2, int(h * .08)),
                   inner_hi=rgba(hot, 180))
        action = {'zl': 'DRIFT' if character == 'sonic' else 'CHAOS', 'zr': 'BOOST', 'l': 'STEP', 'r': 'STEP'}[ctl]
        shown = ('X' if xbox else 'Y') if (scheme == 'classic' and ctl == 'zr') else ({'zl': 'LT', 'l': 'LB', 'r': 'RB', 'zr': 'RT'}[ctl] if xbox else ctl.upper())
        # Accent divider stripe
        d.line((w * .33, h * .28, w * .33, h * .72), fill=rgba(hot, 235), width=max(2, int(h * .035)))
        label_text(d, shown, w * .19, h * .51, h * .30, rgba(pal['bright'], 255))
        label_text(d, action, w * .63, h * .52, h * .20, rgba(hot if held else pal['bright'], 250))
        if ctl in ('l', 'r'):
            y = h * .52; x = w * .41; dx = 1 if ctl == 'r' else -1
            d.line((x - dx * h * .09, y, x + dx * h * .09, y), fill=rgba(hot, 245), width=max(2, int(h * .045)))
            d.polygon([(x + dx * h * .11, y), (x + dx * h * .01, y - h * .07), (x + dx * h * .01, y + h * .07)], fill=rgba(hot, 245))

    elif ctl == 'menu':
        inset = scale * .08
        shape_fill(d, character, (inset, inset, w - inset, h - inset), rgba(face if held else dark, alpha),
                   rgba(hot if held else edge, 240), max(2, int(h * .075)), inner_hi=rgba(hot, 160))
        for j in range(3):
            y = h * (.36 + j * .14)
            col = hot if j == 1 else pal['bright']
            d.line((w * .36, y, w * .64, y), fill=rgba(col, 245), width=max(2, int(h * .048)))

    else:
        inset = scale * .12; box = (inset, inset, w - inset, h - inset)
        if character == 'shadow':
            shape_fill(d, character, box, rgba(face if held else dark, alpha), rgba(edge, 240), max(2, int(scale * .04)), inner_hi=rgba(hot, 160))
        else:
            rounded(d, box, int(scale * .22), rgba(face if held else dark, alpha), rgba(edge, 240), max(2, int(scale * .04)))
            d.ellipse((inset + scale * .06, inset + scale * .06, w - inset - scale * .06, h - inset - scale * .06), outline=rgba(hot, 150), width=max(1, int(scale * .02)))
        label = {'plus': '+', 'minus': '−', 'ls': 'L3', 'rs': 'R3'}.get(ctl, '')
        f = font(scale * (.40 if len(label) < 3 else .32)); tb = d.textbbox((0, 0), label, font=f); tw = tb[2] - tb[0]; th = tb[3] - tb[1]
        d.text(((w - tw) / 2, (h - th) / 2 - tb[1]), label, font=f, fill=rgba(pal['bright'], 255))
    return im

def main():
    lines = SRC.read_text().splitlines()
    layouts = {}
    sprites = []
    for line in lines:
        if not line or line.startswith('#'): continue
        p = line.split('\t')
        if p[0] == 'layout':
            name = p[1]; layouts[name] = (p[4], int(p[2]), int(p[3]))
        elif p[0] == 'sprite':
            sprites.append((p[1], p[2], p[3], p[4], int(p[5]), int(p[6]), int(p[7]), int(p[8])))
    OUT.mkdir(parents=True, exist_ok=True)
    for character, pal in PALETTES.items():
        for scheme in ('standard', 'classic'):
            prefix = f'{character}_{scheme}'
            for layout, (atlas_name, dw, dh) in layouts.items():
                sample = Image.open(OUT / atlas_name).convert('RGBA')
                for xbox in (False, True):
                    atlas = Image.new('RGBA', sample.size, (0, 0, 0, 0))
                    for lay, ctl, part, state, x, y, w, h in sprites:
                        if lay != layout: continue
                        sprite = make_sprite(w, h, ctl, part, state, part, character, pal, scheme, xbox=xbox)
                        atlas.alpha_composite(sprite, (x, y))
                    suffix = f'_xbox_{layout}.png' if xbox else f'_{layout}.png'
                    target = OUT / f'{prefix}{suffix}'; atlas.save(target, optimize=True)
            tsv = OUT / f'{prefix}_theme.tsv'
            if not tsv.exists(): shutil.copy2(SRC, tsv)
    for character in ('sonic', 'shadow'):
        for layout in ('phone', 'tablet'):
            shutil.copy2(OUT / f'{character}_standard_{layout}.png', OUT / f'{character}_{layout}.png')
        shutil.copy2(OUT / f'{character}_standard_theme.tsv', OUT / f'{character}_theme.tsv')
    for layout in ('phone', 'tablet'):
        shutil.copy2(OUT / f'shadow_standard_{layout}.png', OUT / f'{layout}.png')
    shutil.copy2(OUT / 'shadow_standard_theme.tsv', OUT / 'theme.tsv')
    shutil.copy2(OUT / 'shadow_standard_phone.png', OUT / 'phone.png')
    shutil.copy2(OUT / 'shadow_standard_tablet.png', OUT / 'tablet.png')
    print('Redrew Sonic and Shadow standard/classic atlases with HUD game styling.')

if __name__ == '__main__': main()
