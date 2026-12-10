"""Render Spirited Away (Kaonashi / Sea Railway) animated profile assets.

The renderer creates GitHub-safe animated GIFs using Pillow + NumPy with 2x
supersampling so typography, painterly gradients, and Ghibli-inspired motifs
stay crisp and loop smoothly in GitHub README views.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeRemainingColumn
from rich.theme import Theme


console = Console(
    theme=Theme(
        {
            "time": "dim",
            "info": "cyan",
            "success": "green",
            "warning": "yellow",
            "error": "bold red",
            "step": "bold blue",
            "profile": "bright_cyan",
            "worker": "dim",
            "debug": "dim",
        }
    )
)

PROFILE_COLORS = ["cyan", "green", "yellow", "magenta", "blue", "bright_cyan"]
PROFILE_COLOR_CACHE: dict[str, str] = {}


def profile_color(profile_id: str) -> str:
    if profile_id not in PROFILE_COLOR_CACHE:
        index = int(hashlib.md5(profile_id.encode()).hexdigest(), 16) % len(PROFILE_COLORS)
        PROFILE_COLOR_CACHE[profile_id] = PROFILE_COLORS[index]
    return PROFILE_COLOR_CACHE[profile_id]


def log(
    level: str,
    message: str,
    *,
    profile_id: str = "HyyAnk",
    worker_id: str = "renderer-1",
    step: str = "render",
    style: str = "info",
) -> None:
    timestamp = datetime.now().strftime("%H:%M:%S")
    console.print(
        f"[time]{timestamp}[/time] [{style}][{level}][/{style}] "
        f"[worker][T:{worker_id}][/worker] "
        f"[{profile_color(profile_id)}][P:{profile_id}][/{profile_color(profile_id)}] "
        f"[step][STEP:{step}][/step] {message}"
    )


def font_path(*names: str) -> str:
    candidates = [Path("C:/Windows/Fonts") / name for name in names]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return "arial.ttf"


FONT_SERIF = font_path("georgiab.ttf", "palab.ttf", "BASKVILL.TTF", "timesbd.ttf")
FONT_SERIF_ITALIC = font_path("georgiai.ttf", "palai.ttf", "timesi.ttf")
FONT_SANS = font_path("segoeui.ttf", "arial.ttf")
FONT_MONO = font_path("consola.ttf", "cour.ttf")
FONT_JP = font_path("YuGothM.ttc", "YuGothR.ttc", "msgothic.ttc", "segoeui.ttf")

# Spirited Away "Aburaya Night & Sea Railway" Palette
BG = (13, 17, 23)            # #0d1117 Sumi Night
WASHI = (239, 230, 213)      # #efe6d5 Warm cream / Washi paper
MUTED = (169, 180, 194)      # #a9b4c2 Mist slate
VERMILION = (217, 72, 59)    # #d9483b Aburaya lantern red
GOLD = (242, 197, 114)       # #f2c572 Spirit gold
JADE = (126, 200, 184)       # #7ec8b8 Haku mist jade
PLUM = (124, 93, 141)        # #7c5d8d Kaonashi mask markings
WOOD_DARK = (31, 21, 20)     # #1f1514 Vintage train mahogany
WOOD_TRIM = (56, 36, 30)     # #38241e Warm cabin wood trim
VELVET = (108, 30, 38)       # #6c1e26 Plush train seat crimson


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def build_painted_backdrop(width: int, height: int) -> Image.Image:
    """Create a smooth gouache twilight sky and flooded sea backdrop using NumPy."""
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]

    horizon = 0.62
    sky_mask = (y <= horizon).astype(np.float32)
    sea_mask = 1.0 - sky_mask

    sky_t = np.clip(y / horizon, 0.0, 1.0)
    sky_r = 10 + 32 * (sky_t ** 1.6)
    sky_g = 14 + 38 * (sky_t ** 1.4)
    sky_b = 26 + 56 * (sky_t ** 1.2)

    glow_dx = (x - 0.54) / 0.28
    glow_dy = (y - horizon) / 0.16
    horizon_glow = np.exp(-(glow_dx ** 2 + glow_dy ** 2))
    sky_r = sky_r + 22 * horizon_glow
    sky_g = sky_g + 14 * horizon_glow
    sky_b = sky_b + 6 * horizon_glow

    sea_t = np.clip((y - horizon) / (1.0 - horizon), 0.0, 1.0)
    sea_r = 17 - 7 * sea_t + 14 * horizon_glow
    sea_g = 33 - 15 * sea_t + 12 * horizon_glow
    sea_b = 53 - 21 * sea_t + 8 * horizon_glow

    r = sky_r * sky_mask + sea_r * sea_mask
    g = sky_g * sky_mask + sea_g * sea_mask
    b = sky_b * sky_mask + sea_b * sea_mask

    # Soft horizontal gouache brush bands (GIF-compression-friendly)
    rng = np.random.default_rng(42)
    band = rng.normal(0.0, 1.2, (height // 6, 1)).astype(np.float32)
    band_up = np.repeat(band, 6, axis=0)[:height, :]

    rgb = np.stack(
        [
            np.clip(r + band_up, 0, 255),
            np.clip(g + band_up, 0, 255),
            np.clip(b + band_up * 1.1, 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def draw_kaonashi(
    canvas: Image.Image,
    cx: int,
    cy: int,
    scale: float,
    cycle: float,
) -> None:
    """Draw No-Face (Kaonashi) sitting quietly on the train bench with glowing spirit gold."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    bob = math.sin(cycle * math.tau * 2) * 2.5 * scale

    # Soft dark spirit cloak & draped shoulders
    body_pts = [
        (cx - 90 * scale, cy + 195 * scale),
        (cx - 86 * scale, cy + 72 * scale + bob),
        (cx - 65 * scale, cy - 34 * scale + bob),
        (cx - 43 * scale, cy - 95 * scale + bob),
        (cx, cy - 115 * scale + bob),
        (cx + 46 * scale, cy - 92 * scale + bob),
        (cx + 72 * scale, cy - 28 * scale + bob),
        (cx + 88 * scale, cy + 88 * scale + bob),
        (cx + 96 * scale, cy + 195 * scale),
    ]
    draw.polygon(body_pts, fill=(10, 11, 18, 240))

    # Subtle warm amber rim-light on Kaonashi's left contour (from cabin lamp)
    for offset, alpha in [(5, 36), (2, 72)]:
        draw.line(
            [
                (cx - 44 * scale + offset, cy - 92 * scale + bob),
                (cx - 65 * scale + offset, cy - 32 * scale + bob),
                (cx - 84 * scale + offset, cy + 74 * scale + bob),
                (cx - 87 * scale + offset, cy + 188 * scale),
            ],
            fill=(*GOLD, alpha),
            width=max(2, int(4 * scale)),
        )

    # Subtle mist-jade moonlight rim on right shoulder
    draw.line(
        [
            (cx + 46 * scale, cy - 90 * scale + bob),
            (cx + 71 * scale, cy - 26 * scale + bob),
            (cx + 86 * scale, cy + 84 * scale + bob),
        ],
        fill=(*JADE, 55),
        width=max(2, int(3 * scale)),
    )

    # Folded quiet sleeves / hands resting politely
    draw.pieslice(
        (
            cx - 58 * scale,
            cy + 44 * scale + bob,
            cx + 54 * scale,
            cy + 148 * scale + bob,
        ),
        start=10,
        end=175,
        fill=(18, 20, 31, 245),
        outline=(42, 46, 66, 180),
        width=max(1, int(2 * scale)),
    )

    # Soft mask glow halo
    mx, my = cx - 4 * scale, cy - 34 * scale + bob
    halo = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    halo_draw = ImageDraw.Draw(halo)
    halo_draw.ellipse(
        (mx - 64 * scale, my - 78 * scale, mx + 64 * scale, my + 78 * scale),
        fill=(*GOLD, 30),
    )
    halo = halo.filter(ImageFilter.GaussianBlur(radius=int(18 * scale)))
    canvas.alpha_composite(halo)

    # Iconic pale-ivory oval mask
    mw, mh = 43 * scale, 57 * scale
    draw.ellipse(
        (mx - mw, my - mh, mx + mw, my + mh),
        fill=(*WASHI, 255),
        outline=(212, 198, 174, 255),
        width=max(1, int(2 * scale)),
    )
    draw.arc(
        (mx - mw + 4 * scale, my - mh + 4 * scale, mx + mw - 3 * scale, my + mh - 4 * scale),
        start=-55,
        end=65,
        fill=(196, 184, 164, 185),
        width=max(2, int(5 * scale)),
    )

    # Purple geometric brow diamonds & cheek marks
    eye_y = my - 8 * scale
    for ex in (mx - 16 * scale, mx + 15 * scale):
        draw.polygon(
            [
                (ex, eye_y - 24 * scale),
                (ex - 6 * scale, eye_y - 12 * scale),
                (ex + 6 * scale, eye_y - 12 * scale),
            ],
            fill=(*PLUM, 235),
        )
        draw.ellipse(
            (ex - 8 * scale, eye_y - 4.2 * scale, ex + 8 * scale, eye_y + 4.2 * scale),
            fill=(20, 22, 32, 255),
        )
        draw.polygon(
            [
                (ex - 5 * scale, eye_y + 9 * scale),
                (ex + 5 * scale, eye_y + 9 * scale),
                (ex + 2 * scale, eye_y + 27 * scale),
                (ex - 2 * scale, eye_y + 27 * scale),
            ],
            fill=(*PLUM, 225),
        )

    # Quiet, enigmatic flat mouth line
    draw.line(
        [(mx - 10 * scale, my + 30 * scale), (mx + 10 * scale, my + 30 * scale)],
        fill=(26, 28, 38, 225),
        width=max(2, int(2.6 * scale)),
    )

    # Floating tiny golden spirit motes drifting gently from Kaonashi's hands
    for mote_idx in range(6):
        phase = (cycle + mote_idx * 0.17) % 1.0
        mote_x = cx - 32 * scale + math.sin(phase * math.tau + mote_idx) * 20 * scale
        mote_y = cy + 62 * scale - phase * 92 * scale
        alpha = int(205 * math.sin(phase * math.pi))
        rad = (2.2 + (mote_idx % 2) * 1.2) * scale
        draw.ellipse(
            (mote_x - rad, mote_y - rad, mote_x + rad, mote_y + rad),
            fill=(*GOLD, alpha),
        )

    canvas.alpha_composite(layer)


_HERO_BACKDROP_2X: Image.Image | None = None


def get_hero_backdrop_2x() -> Image.Image:
    global _HERO_BACKDROP_2X
    if _HERO_BACKDROP_2X is None:
        _HERO_BACKDROP_2X = build_painted_backdrop(2400, 960)
    return _HERO_BACKDROP_2X


def render_hero(frame: int, total: int, width: int = 1200, height: int = 480) -> Image.Image:
    """Render the Spirited Away Sea Railway hero banner at 2x supersampling."""
    w2, h2 = width * 2, height * 2
    cycle = frame / total

    base = get_hero_backdrop_2x().copy().convert("RGBA")
    scene = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(scene)

    horizon_y = int(h2 * 0.62)

    # 1. Stars & crescent moon in the night sky
    star_rng = np.random.default_rng(7)
    for idx in range(46):
        sx = int(star_rng.integers(120, w2 - 120))
        sy = int(star_rng.integers(75, horizon_y - 70))
        twinkle = 0.45 + 0.55 * math.sin(cycle * math.tau * 2 + idx * 0.9)
        sr = 2 + (idx % 3)
        color = WASHI if idx % 4 else GOLD
        draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*color, int(185 * twinkle)))

    # Crescent moon in upper center sky
    moon_x, moon_y = 1280, 195
    draw.ellipse((moon_x - 34, moon_y - 34, moon_x + 34, moon_y + 34), fill=(*GOLD, 225))
    draw.ellipse((moon_x - 16, moon_y - 42, moon_x + 48, moon_y + 24), fill=(15, 22, 38, 255))

    # Shimmering moonlit & golden lantern water ripples on the flooded sea
    for row_idx in range(18):
        ry = horizon_y + 18 + row_idx * 16
        ripple_drift = math.sin(cycle * math.tau * 2 + row_idx * 0.7) * 24
        rx_center = 1280 + ripple_drift
        rw = 32 + row_idx * 6
        alpha = max(18, 120 - row_idx * 5)
        draw.rounded_rectangle(
            (rx_center - rw, ry, rx_center + rw, ry + 4),
            radius=2,
            fill=(*GOLD, alpha),
        )
        rx2 = (680 + row_idx * 47 - int(cycle * 240)) % (w2 - 240) + 120
        draw.line((rx2, ry + 6, rx2 + 52, ry + 6), fill=(*JADE, max(14, alpha // 2)), width=2)

    # 2. Distant Aburaya island silhouette & warm bathhouse lights drifting slowly
    island_shift = -int(cycle * 80)
    ix = 1350 + island_shift
    draw.polygon(
        [
            (ix - 210, horizon_y),
            (ix - 150, horizon_y - 32),
            (ix - 90, horizon_y - 24),
            (ix - 40, horizon_y - 78),
            (ix + 10, horizon_y - 96),
            (ix + 58, horizon_y - 72),
            (ix + 110, horizon_y - 30),
            (ix + 180, horizon_y),
        ],
        fill=(12, 16, 26, 220),
    )
    for lx, ly in [(-24, -46), (0, -64), (24, -44), (-68, -18), (62, -20), (12, -24)]:
        draw.ellipse((ix + lx - 4, horizon_y + ly - 4, ix + lx + 4, horizon_y + ly + 4), fill=(*VERMILION, 200))
        draw.ellipse((ix + lx - 2, horizon_y + ly - 2, ix + lx + 2, horizon_y + ly + 2), fill=(*GOLD, 235))

    # 3. Passing Sea-Railway wooden utility poles & sweeping catenary wires (seamless loop)
    pole_spacing = 800
    pole_offset = int((cycle * 3 * pole_spacing) % pole_spacing)
    pole_xs = [x for x in range(-pole_spacing, w2 + pole_spacing, pole_spacing)]
    scrolled_poles = [px - pole_offset for px in pole_xs]
    for idx in range(len(scrolled_poles) - 1):
        p1, p2 = scrolled_poles[idx], scrolled_poles[idx + 1]
        wire_pts = []
        for step in range(21):
            t = step / 20
            wx = p1 + (p2 - p1) * t
            wy = 215 + math.sin(t * math.pi) * 58
            wire_pts.append((wx, wy))
        draw.line(wire_pts, fill=(10, 13, 22, 165), width=4)
        draw.rectangle((p1 - 7, 130, p1 + 7, horizon_y + 180), fill=(11, 14, 23, 195))
        draw.rectangle((p1 - 44, 195, p1 + 44, 207), fill=(11, 14, 23, 195))
        draw.ellipse((p1 - 4, 187, p1 + 4, 195), fill=(*GOLD, 155))

    # 4. Vintage Wooden Sea Railway Carriage Frame (Foreground Interior)
    draw.rectangle((0, 0, w2, 76), fill=(*WOOD_DARK, 255))
    draw.rectangle((0, 72, w2, 86), fill=(*WOOD_TRIM, 255))
    draw.rectangle((0, 0, 86, h2), fill=(*WOOD_DARK, 255))
    draw.rectangle((w2 - 86, 0, w2, h2), fill=(*WOOD_DARK, 255))
    draw.rectangle((0, h2 - 148, w2, h2), fill=(*WOOD_DARK, 255))

    # Vertical wooden window mullions separating the panoramic train windows
    for mx in (930, 1520):
        draw.rectangle((mx - 18, 76, mx + 18, h2 - 148), fill=(*WOOD_DARK, 255))
        draw.rectangle((mx - 10, 86, mx + 10, h2 - 148), fill=(*WOOD_TRIM, 255))

    # Window sill rail
    draw.rectangle((76, h2 - 166, w2 - 76, h2 - 140), fill=(*WOOD_TRIM, 255))
    draw.line((76, h2 - 166, w2 - 76, h2 - 166), fill=(120, 82, 58, 220), width=4)

    # Overhead brass handrail & gently swaying leather train straps (positioned clear of left eyebrow)
    draw.line((90, 118, w2 - 90, 118), fill=(176, 136, 76, 225), width=6)
    sway = math.sin(cycle * math.tau) * 8
    for strap_x in (830, 1140, 1420, 1740):
        draw.line((strap_x, 118, strap_x + sway, 178), fill=(112, 68, 48, 230), width=7)
        draw.polygon(
            [
                (strap_x + sway, 174),
                (strap_x + sway - 18, 212),
                (strap_x + sway + 18, 212),
            ],
            outline=(158, 116, 72, 235),
            fill=(24, 18, 20, 120),
            width=4,
        )

    # Warm brass cabin dome lamps casting soft amber light
    lamp_halo = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    lamp_draw = ImageDraw.Draw(lamp_halo)
    for lx in (560, 1680):
        pulse = 1.0 + 0.06 * math.sin(cycle * math.tau * 2 + lx)
        r_glow = int(260 * pulse)
        lamp_draw.ellipse((lx - r_glow, -40, lx + r_glow, r_glow), fill=(*GOLD, 38))
        draw.pieslice((lx - 42, 48, lx + 42, 106), start=0, end=180, fill=(248, 218, 150, 245))
        draw.rectangle((lx - 52, 44, lx + 52, 58), fill=(172, 132, 72, 255))
    lamp_halo = lamp_halo.filter(ImageFilter.GaussianBlur(radius=42))
    scene.alpha_composite(lamp_halo)

    # Plush crimson velvet train bench on the right half (backrest + seat cushion)
    draw.rounded_rectangle(
        (1460, h2 - 220, w2 - 86, h2 - 36),
        radius=28,
        fill=(*VELVET, 255),
        outline=(158, 52, 58, 220),
        width=4,
    )
    draw.rounded_rectangle(
        (1460, h2 - 196, w2 - 86, h2 - 150),
        radius=18,
        fill=(136, 42, 50, 255),
    )

    base.alpha_composite(scene)

    # 5. Draw Kaonashi (Vô Diện) seated calmly by the right-hand train window
    draw_kaonashi(base, cx=1940, cy=570, scale=1.82, cycle=cycle)

    # 6. Editorial Ghibli Typography on the calm left window space
    scrim = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    sdraw.ellipse((60, 140, 1280, 780), fill=(9, 13, 22, 118))
    scrim = scrim.filter(ImageFilter.GaussianBlur(radius=60))
    base.alpha_composite(scrim)

    text_layer = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(text_layer)

    serif_hero = font(FONT_SERIF, 270)
    serif_sub = font(FONT_SERIF_ITALIC, 44)
    mono_tag = font(FONT_MONO, 24)
    jp_tag = font(FONT_JP, 26)

    tdraw.text((150, 165), "SIXTH STATION  //", fill=(*GOLD, 240), font=mono_tag)
    tag_w = tdraw.textlength("SIXTH STATION  //  ", font=mono_tag)
    tdraw.text((150 + tag_w, 161), "千と千尋", fill=(*WASHI, 215), font=jp_tag)
    tdraw.line((150, 210, 760, 210), fill=(*JADE, 160), width=3)

    title_x, title_y = 148, 395
    tdraw.text((title_x + 6, title_y + 8), "HyyAnk", fill=(7, 10, 16, 185), font=serif_hero, anchor="lm")
    tdraw.text((title_x, title_y), "HyyAnk", fill=(*WASHI, 255), font=serif_hero, anchor="lm")

    rule_progress = 0.85 + 0.15 * math.sin(cycle * math.tau)
    tdraw.line((154, 542, int(154 + 860 * rule_progress), 542), fill=(*VERMILION, 235), width=5)
    tdraw.line((154, 558, 660, 558), fill=(*GOLD, 210), width=3)

    tdraw.text((154, 610), "I design systems that move.", fill=(*GOLD, 245), font=serif_sub)
    tdraw.text((154, 720), "PRODUCT  /  VISUAL  /  INTERACTION  /  CODE", fill=(*MUTED, 220), font=mono_tag)

    base.alpha_composite(text_layer)
    return base.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)


def cubic_point(t: float) -> tuple[float, float]:
    segments = [
        ((100, 150), (205, 40), (320, 40), (430, 114)),
        ((430, 114), (545, 212), (650, 212), (760, 160)),
        ((760, 160), (880, 40), (995, 40), (1100, 150)),
    ]
    segment = min(2, int(t * 3))
    local = (t * 3) - segment
    p0, p1, p2, p3 = segments[segment]
    inv = 1 - local
    x = inv**3 * p0[0] + 3 * inv**2 * local * p1[0] + 3 * inv * local**2 * p2[0] + local**3 * p3[0]
    y = inv**3 * p0[1] + 3 * inv**2 * local * p1[1] + 3 * inv * local**2 * p2[1] + local**3 * p3[1]
    return x, y


def render_process(frame: int, total: int, width: int = 1200, height: int = 266) -> Image.Image:
    """Render Susuwatari (soot sprite) carrying a Konpeito star across 4 Aburaya lantern stations."""
    image = Image.new("RGBA", (width, height), (*BG, 255))
    cycle = frame / total

    # Translucent ripple layer
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for y_row in range(36, height, 46):
        for x_col in range(28, width, 130):
            shift = int(math.sin(cycle * math.tau + y_row) * 8)
            odraw.line((x_col + shift, y_row, x_col + shift + 34, y_row), fill=(126, 200, 184, 24), width=1)

    labels = [
        (100, 150, "FRAME", "構想"),
        (430, 114, "EXPLORE", "探索"),
        (760, 160, "PROTOTYPE", "試作"),
        (1100, 150, "SHIP", "出航"),
    ]

    # Sea Railway curved track (double rail)
    path_points = [cubic_point(i / 90) for i in range(91)]
    odraw.line(path_points, fill=(56, 72, 92, 220), width=4)
    odraw.line([(px, py + 4) for px, py in path_points], fill=(28, 38, 52, 220), width=2)

    # Soft lantern glow halos (alpha-composited properly via blurred layer)
    glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    for index, (x, y, _, _) in enumerate(labels):
        pulse = 1.0 + 0.16 * math.sin(cycle * math.tau * 2 + index * 1.4)
        halo_r = int(28 * pulse)
        gdraw.ellipse((x - halo_r, y - halo_r, x + halo_r, y + halo_r), fill=(*GOLD, 68))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=9))
    image.alpha_composite(glow_layer)

    image.alpha_composite(overlay)
    draw = ImageDraw.Draw(image)
    title_font = font(FONT_MONO, 14)
    jp_font = font(FONT_JP, 12)

    # Crisp glowing Aburaya paper lanterns & labels
    for index, (x, y, label, jp_label) in enumerate(labels):
        pulse = 1.0 + 0.12 * math.sin(cycle * math.tau * 2 + index * 1.4)
        ring_r = int(24 * pulse)
        draw.ellipse((x - ring_r, y - ring_r, x + ring_r, y + ring_r), outline=(*GOLD, 120), width=1)
        draw.rounded_rectangle((x - 10, y - 13, x + 10, y + 13), radius=6, fill=VERMILION, outline=GOLD, width=2)
        draw.rectangle((x - 6, y - 16, x + 6, y - 13), fill=(30, 22, 20))
        draw.rectangle((x - 6, y + 13, x + 6, y + 16), fill=(30, 22, 20))
        draw.line((x - 9, y, x + 9, y), fill=(255, 195, 110), width=1)

        draw.text((x, y + 40), label, fill=WASHI, font=title_font, anchor="mm")
        draw.text((x, y + 58), jp_label, fill=GOLD, font=jp_font, anchor="mm")

    # Sparkle trail behind the Susuwatari
    sparkle_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(sparkle_layer)
    for trail_i in range(1, 6):
        t_back = (cycle - trail_i * 0.016) % 1.0
        tx, ty = cubic_point(t_back)
        tr = 4.2 - trail_i * 0.65
        sdraw.ellipse((tx - tr, ty - tr, tx + tr, ty + tr), fill=(*GOLD, 195 - trail_i * 34))
    image.alpha_composite(sparkle_layer)

    # Susuwatari (soot sprite) carrying a glowing Konpeito star candy
    draw = ImageDraw.Draw(image)
    rx, ry = cubic_point(cycle % 1.0)
    bob_y = ry + math.sin(cycle * math.tau * 8) * 2.5

    for spike in range(12):
        ang = spike * (math.tau / 12) + cycle * 2.5
        sx = rx + math.cos(ang) * 16
        sy = bob_y + math.sin(ang) * 16
        draw.line((rx, bob_y, sx, sy), fill=(18, 19, 24), width=3)
    draw.ellipse((rx - 13, bob_y - 13, rx + 13, bob_y + 13), fill=(12, 13, 18), outline=(74, 80, 96), width=1)

    draw.ellipse((rx - 8, bob_y - 5, rx - 1, bob_y + 3), fill=WASHI)
    draw.ellipse((rx + 1, bob_y - 5, rx + 8, bob_y + 3), fill=WASHI)
    draw.ellipse((rx - 5, bob_y - 2, rx - 2, bob_y + 1), fill=(12, 13, 18))
    draw.ellipse((rx + 3, bob_y - 2, rx + 6, bob_y + 1), fill=(12, 13, 18))

    kx, ky = rx + 11, bob_y - 15
    draw.polygon([(kx, ky - 6), (kx + 5, ky), (kx, ky + 6), (kx - 5, ky)], fill=JADE, outline=WASHI)
    return image.convert("RGB")


def render_terminal(frame: int, total: int, width: int = 1200, height: int = 400) -> Image.Image:
    """Render an Aburaya Sea Railway Ticket terminal typing npx create-HyyAnk-design."""
    image = Image.new("RGBA", (width, height), (*BG, 255))
    cycle = frame / total

    mote_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    mdraw = ImageDraw.Draw(mote_layer)
    for i in range(14):
        mx = (85 * i + int(cycle * 90)) % width
        my = int(35 + ((i * 53) % (height - 70)) + math.sin(cycle * math.tau + i) * 12)
        alpha = int(95 + 80 * math.sin(cycle * math.tau * 2 + i))
        mdraw.ellipse((mx - 2, my - 2, mx + 2, my + 2), fill=(*GOLD, alpha))
    image.alpha_composite(mote_layer)

    draw = ImageDraw.Draw(image)
    card_left, card_top, card_right, card_bottom = 92, 42, 1108, 354
    draw.rounded_rectangle(
        (card_left, card_top, card_right, card_bottom),
        radius=18,
        fill=(22, 27, 37, 255),
        outline=(84, 70, 58, 255),
        width=2,
    )
    draw.rounded_rectangle(
        (card_left + 16, card_top + 16, card_right - 16, card_bottom - 16),
        radius=12,
        fill=(14, 18, 26, 255),
        outline=(54, 62, 78, 255),
        width=1,
    )
    # Rounded top header strip aligned cleanly inside the inner ticket frame
    header_bottom = card_top + 88
    draw.rounded_rectangle(
        (card_left + 17, card_top + 17, card_right - 17, header_bottom),
        radius=11,
        fill=(26, 24, 34, 255),
    )
    draw.rectangle((card_left + 17, header_bottom - 12, card_right - 17, header_bottom), fill=(26, 24, 34, 255))
    draw.line((card_left + 17, header_bottom, card_right - 17, header_bottom), fill=(84, 68, 54, 220), width=1)

    # Clean ticket side punch notches on the outer border
    for nx in (card_left, card_right):
        draw.ellipse((nx - 14, 182, nx + 14, 210), fill=(*BG, 255), outline=(84, 70, 58, 255), width=2)
    draw.rectangle((card_left - 16, 180, card_left - 1, 212), fill=(*BG, 255))
    draw.rectangle((card_right + 1, 180, card_right + 16, 212), fill=(*BG, 255))

    title_font = font(FONT_SERIF, 24)
    command_font = font(FONT_MONO, 35)
    meta_font = font(FONT_MONO, 14)
    jp_stamp_font = font(FONT_JP, 18)

    # Miniature Kaonashi mask icon in header
    mx, my = 152, 86
    draw.ellipse((mx - 14, my - 18, mx + 14, my + 18), fill=WASHI, outline=GOLD, width=1)
    draw.ellipse((mx - 8, my - 4, mx - 3, my + 1), fill=(18, 20, 28))
    draw.ellipse((mx + 3, my - 4, mx + 8, my + 1), fill=(18, 20, 28))
    draw.line((mx - 5, my + 3, mx - 5, my + 10), fill=PLUM, width=2)
    draw.line((mx + 5, my + 3, mx + 5, my + 10), fill=PLUM, width=2)
    draw.line((mx - 4, my + 11, mx + 4, my + 11), fill=(18, 20, 28), width=2)

    draw.text((184, 73), "Sixth Station — Sea Railway Ticket", fill=WASHI, font=title_font)

    # Red Japanese Hanko seal on top right of ticket
    draw.rounded_rectangle((1024, 65, 1066, 107), radius=6, fill=(42, 18, 22), outline=VERMILION, width=2)
    draw.text((1045, 86), "油", fill=VERMILION, font=jp_stamp_font, anchor="mm")

    command = "npx create-HyyAnk-design"
    type_start = 8
    type_end = 43
    hold_end = 55
    if frame < type_start:
        visible_count = 0
    elif frame <= type_end:
        progress = (frame - type_start) / max(1, type_end - type_start)
        visible_count = min(len(command), 1 + int(progress * len(command)))
    elif frame <= hold_end:
        visible_count = len(command)
    else:
        erase_progress = (frame - hold_end) / max(1, total - hold_end - 1)
        visible_count = max(0, len(command) - int(erase_progress * len(command)))

    prompt_x, command_y = 155, 218
    draw.text((prompt_x, command_y), "~", fill=JADE, font=command_font, anchor="lm")
    command_x = 202
    visible = command[:visible_count]
    first_token = visible[: min(3, len(visible))]
    rest = visible[3:] if len(visible) > 3 else ""
    draw.text((command_x, command_y), first_token, fill=VERMILION, font=command_font, anchor="lm")
    first_width = draw.textlength(first_token, font=command_font)
    draw.text((command_x + first_width, command_y), rest, fill=WASHI, font=command_font, anchor="lm")
    typed_width = draw.textlength(visible, font=command_font)

    cursor_visible = (frame // 4) % 2 == 0 or (type_start <= frame <= type_end)
    if cursor_visible:
        cursor_x = command_x + typed_width + 6
        draw.rectangle((cursor_x, command_y - 22, cursor_x + 4, command_y + 23), fill=GOLD)

    # Cute tiny Susuwatari sitting on bottom-right above metadata
    sx, sy = 1044, 250 + int(math.sin(cycle * math.tau * 2) * 1.5)
    for sp in range(10):
        ang = sp * (math.tau / 10) + cycle * 1.5
        draw.line((sx, sy, sx + math.cos(ang) * 12, sy + math.sin(ang) * 12), fill=(22, 24, 30), width=2)
    draw.ellipse((sx - 10, sy - 10, sx + 10, sy + 10), fill=(10, 11, 16), outline=(60, 66, 80), width=1)
    blink = frame % 32 in (0, 1)
    if not blink:
        draw.ellipse((sx - 6, sy - 4, sx - 1, sy + 2), fill=WASHI)
        draw.ellipse((sx + 1, sy - 4, sx + 6, sy + 2), fill=WASHI)
        draw.ellipse((sx - 4, sy - 2, sx - 2, sy), fill=(10, 11, 16))
        draw.ellipse((sx + 3, sy - 2, sx + 5, sy), fill=(10, 11, 16))
    else:
        draw.line((sx - 6, sy - 1, sx - 1, sy - 1), fill=WASHI, width=1)
        draw.line((sx + 1, sy - 1, sx + 6, sy - 1), fill=WASHI, width=1)

    draw.text((155, 298), "TICKET NO. 06  //  ABURAYA -> SWAMP BOTTOM", fill=(134, 146, 162), font=meta_font)
    draw.text((1054, 298), "HYYANK / STUDIO", fill=GOLD, font=meta_font, anchor="ra")
    return image.convert("RGB")


def save_gif(frames: list[Image.Image], path: Path, duration: int, colors: int = 64) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Build one shared global palette from a representative frame for high LZW compression
    palette_source = frames[len(frames) // 3].quantize(
        colors=colors,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    )
    quantized = [
        frame.quantize(palette=palette_source, dither=Image.Dither.NONE)
        for frame in frames
    ]
    quantized[0].save(
        path,
        save_all=True,
        append_images=quantized[1:],
        duration=duration,
        loop=0,
        optimize=True,
        disposal=2,
    )


def render_asset(
    name: str,
    count: int,
    renderer,
    output: Path,
    progress: Progress,
    *,
    colors: int = 64,
) -> None:
    task_id = progress.add_task(name, total=count)
    frames: list[Image.Image] = []
    for frame in range(count):
        frames.append(renderer(frame, count))
        progress.advance(task_id)
    save_gif(frames, output, duration=100, colors=colors)
    log("OK", f"Rendered {output.name} ({output.stat().st_size:,} bytes)", step=name, style="success")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("assets"))
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    started = time.perf_counter()

    log(
        "INFO",
        "Starting Spirited Away Sea Train render | config=1200px canvas, 48-64 frames, 10fps",
        step="startup",
    )
    if args.debug:
        log("DEBUG", f"Output directory: {args.output_dir.resolve()}", step="startup", style="debug")

    try:
        with Progress(
            TextColumn("[step]{task.description}[/step]"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeRemainingColumn(),
            console=console,
        ) as progress:
            render_asset("hero-sea-train", 48, render_hero, args.output_dir / "hyyank-hero.gif", progress, colors=64)
            render_asset("susuwatari-loop", 48, render_process, args.output_dir / "design-process.gif", progress, colors=64)
            render_asset("railway-ticket", 64, render_terminal, args.output_dir / "hyyank-terminal.gif", progress, colors=64)
    except Exception as exc:
        log(
            "ERROR",
            f"Render failed: {exc}. Verify Pillow, NumPy, and Windows font paths.",
            step="render",
            style="error",
        )
        return 1

    elapsed = time.perf_counter() - started
    log(
        "DONE",
        f"Final summary | total=3 success=3 failed=0 elapsed={elapsed:.2f}s",
        step="summary",
        style="success",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
