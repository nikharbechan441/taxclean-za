"""Graphics primitives for the TaxClean video studio.

Design tokens, easing library, premultiplied uint8 layers with cv2-based blits,
tracked/gradient text, elevated cards (shadow + gradient border), backdrop with
dot grid / glow / grain / vignette, vector icons and a browser-chrome frame.
Everything here is pure drawing code (no scene logic) so compositor.py stays readable.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Design tokens (art_direction.md section 2)
# ---------------------------------------------------------------------------
BG0 = (5, 8, 15)
BG1 = (11, 18, 32)
SURFACE = (16, 26, 46)
SURFACE_HI = (22, 35, 61)
TEXT = (248, 250, 252)
TEXT_2 = (168, 181, 202)
BRAND = (16, 185, 129)
BRAND_HI = (52, 211, 153)
BRAND_DK = (5, 150, 105)
INFO = (56, 189, 248)
WARN = (251, 191, 36)
BAD = (248, 113, 113)
CHROME_BG = (27, 36, 54)
CHROME_LINE = (43, 55, 80)

# legacy aliases (catalog.py history)
EMERALD, EMERALD_GLOW, CYAN, AMBER = BRAND, BRAND_HI, INFO, WARN
TEXT_WHITE, TEXT_MUTED, RED_SOFT = TEXT, TEXT_2, BAD

_FD = "C:/Windows/Fonts/"
F_BLACK = _FD + "seguibl.ttf"
F_BOLD = _FD + "segoeuib.ttf"
F_SEMI = _FD + "seguisb.ttf"
F_REG = _FD + "segoeui.ttf"
F_LIGHT = _FD + "segoeuisl.ttf"
F_MONO = _FD + "consolab.ttf"

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    size = max(8, int(size))
    key = (path, size)
    if key not in _FONT_CACHE:
        for cand in (path, F_BOLD, F_REG, "C:/Windows/Fonts/arial.ttf"):
            if Path(cand).exists():
                _FONT_CACHE[key] = ImageFont.truetype(cand, size)
                break
        else:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


# ---------------------------------------------------------------------------
# Easing library (motion_direction.md section 1)
# ---------------------------------------------------------------------------
def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else b if x > b else x


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def out_expo(x: float) -> float:
    x = clamp(x)
    return 1.0 if x >= 1.0 else 1.0 - 2.0 ** (-10.0 * x)


def out_quart(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 4


def out_cubic(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def in_out_quart(x: float) -> float:
    x = clamp(x)
    return 8 * x ** 4 if x < 0.5 else 1 - ((-2 * x + 2) ** 4) / 2


def in_out_cubic(x: float) -> float:
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def out_back(x: float, s: float = 1.4) -> float:
    x = clamp(x)
    return 1.0 + (s + 1.0) * (x - 1.0) ** 3 + s * (x - 1.0) ** 2


def spring(x: float) -> float:
    x = clamp(x)
    return 1.0 - math.exp(-6.0 * x) * math.cos(9.0 * x)


def smoothstep5(x: float) -> float:
    x = clamp(x)
    return x * x * x * (x * (6 * x - 15) + 10)


def fade(t: float, t0: float, dur: float) -> float:
    """Opacity that finishes before the position move (60% of move duration, out_quart)."""
    return out_quart((t - t0) / max(1e-6, dur * 0.6))


# ---------------------------------------------------------------------------
# Premultiplied uint8 layers + cv2 blits
# ---------------------------------------------------------------------------
def pil_to_bgr(im: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(im.convert("RGB"), dtype=np.uint8), cv2.COLOR_RGB2BGR)


def pack_layer(im: Image.Image, crop_bbox: bool = False) -> tuple[dict[str, Any], int, int]:
    rgba_im = im.convert("RGBA")
    ox = oy = 0
    if crop_bbox:
        bb = rgba_im.getbbox()
        if bb is not None:
            ox, oy = bb[0], bb[1]
            rgba_im = rgba_im.crop(bb)
    arr = np.array(rgba_im, dtype=np.uint8)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
    a = arr[:, :, 3]
    a3 = cv2.merge([a, a, a])
    pre = cv2.multiply(bgr, a3, scale=1.0 / 255.0)
    return {"pre": pre, "inv": 255 - a3, "a3": a3, "w": bgr.shape[1], "h": bgr.shape[0]}, ox, oy


def blit(dst: np.ndarray, layer: dict[str, Any], x: int, y: int, opacity: float = 1.0) -> None:
    """Alpha-composite a packed layer onto dst (BGR uint8) in place, clipped to dst."""
    if opacity <= 0.012:
        return
    H, W = dst.shape[:2]
    sw, sh = layer["w"], layer["h"]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + sw), min(H, y + sh)
    if x1 <= x0 or y1 <= y0:
        return
    sx0, sy0 = x0 - x, y0 - y
    sx1, sy1 = sx0 + (x1 - x0), sy0 + (y1 - y0)
    roi = dst[y0:y1, x0:x1]
    pre = layer["pre"][sy0:sy1, sx0:sx1]
    if opacity >= 0.99:
        inv = layer["inv"][sy0:sy1, sx0:sx1]
    else:
        pre = cv2.convertScaleAbs(pre, alpha=opacity)
        inv = cv2.convertScaleAbs(layer["a3"][sy0:sy1, sx0:sx1], alpha=-opacity, beta=255)
    roi[:] = cv2.add(cv2.multiply(roi, inv, scale=1.0 / 255.0), pre)


def blit_add(dst: np.ndarray, add_bgr: np.ndarray, x: int, y: int, gain: float = 1.0) -> None:
    """Additive light (glows) clipped to dst."""
    if gain <= 0.01:
        return
    H, W = dst.shape[:2]
    sh, sw = add_bgr.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + sw), min(H, y + sh)
    if x1 <= x0 or y1 <= y0:
        return
    src = add_bgr[y0 - y:y1 - y, x0 - x:x1 - x]
    if gain < 0.99:
        src = cv2.convertScaleAbs(src, alpha=gain)
    roi = dst[y0:y1, x0:x1]
    roi[:] = cv2.add(roi, src)


def blit_mul(dst: np.ndarray, inv_bgr: np.ndarray, x: int, y: int) -> None:
    """Multiply (shadow) with a uint8 map where 255 = unchanged."""
    H, W = dst.shape[:2]
    sh, sw = inv_bgr.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + sw), min(H, y + sh)
    if x1 <= x0 or y1 <= y0:
        return
    roi = dst[y0:y1, x0:x1]
    roi[:] = cv2.multiply(roi, inv_bgr[y0 - y:y1 - y, x0 - x:x1 - x], scale=1.0 / 255.0)


def scaled_layer(layer: dict[str, Any], s: float) -> dict[str, Any]:
    w = max(1, int(round(layer["w"] * s)))
    h = max(1, int(round(layer["h"] * s)))
    pre = cv2.resize(layer["pre"], (w, h), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    a3 = cv2.resize(layer["a3"], (w, h), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    return {"pre": pre, "inv": 255 - a3, "a3": a3, "w": w, "h": h}


# ---------------------------------------------------------------------------
# Text (tracking, wrapping, gradient)
# ---------------------------------------------------------------------------
def text_w(fnt: ImageFont.FreeTypeFont, text: str, tracking_px: float = 0.0) -> float:
    if not tracking_px:
        return float(fnt.getlength(text))
    return float(sum(fnt.getlength(ch) for ch in text) + tracking_px * (len(text) - 1))


def wrap_lines(text: str, fnt: ImageFont.FreeTypeFont, max_w: float, tracking_px: float = 0.0) -> list[str]:
    lines: list[str] = []
    cur: list[str] = []
    for word in [x for x in text.split(" ") if x]:
        cand = " ".join(cur + [word])
        if cur and text_w(fnt, cand, tracking_px) > max_w:
            lines.append(" ".join(cur))
            cur = [word]
        else:
            cur.append(word)
    if cur:
        lines.append(" ".join(cur))
    return lines


def balanced_wrap(text: str, fnt: ImageFont.FreeTypeFont, max_w: float, tracking_px: float = 0.0) -> list[str]:
    """Wrap, then rebalance so the last line is never a single orphan word."""
    lines = wrap_lines(text, fnt, max_w, tracking_px)
    if len(lines) >= 2 and len(lines[-1].split()) == 1 and len(lines[-2].split()) > 2:
        prev_words = lines[-2].split()
        moved = prev_words.pop()
        lines[-2] = " ".join(prev_words)
        lines[-1] = moved + " " + lines[-1]
    return lines


def _lerp_col(c0, c1, t):
    return tuple(int(round(c0[i] + (c1[i] - c0[i]) * t)) for i in range(3))


def text_image(
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: tuple[int, ...] = TEXT,
    tracking_px: float = 0.0,
    pad: int = 10,
    grad: tuple[tuple[int, int, int], tuple[int, int, int]] | None = None,
    grad_x: tuple[float, float] | None = None,
    stroke: int = 0,
    stroke_fill: tuple[int, ...] = (0, 0, 0),
) -> tuple[Image.Image, int]:
    """Render single-line text to RGBA. Returns (image, baseline_y). Gradient is horizontal
    (grad_x = (x_start, x_end) in this image's glyph-space coordinates)."""
    tw = int(math.ceil(text_w(fnt, text, tracking_px)))
    asc, desc = fnt.getmetrics()
    W = tw + pad * 2 + stroke * 2
    H = asc + desc + pad * 2 + stroke * 2
    base = pad + stroke + asc
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    x = float(pad + stroke)
    if tracking_px:
        for ch in text:
            md.text((x, base), ch, font=fnt, fill=255, anchor="ls")
            x += fnt.getlength(ch) + tracking_px
    else:
        md.text((x, base), text, font=fnt, fill=255, anchor="ls")
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if stroke:
        sm = Image.new("L", (W, H), 0)
        sd = ImageDraw.Draw(sm)
        x = float(pad + stroke)
        for ch in text if tracking_px else [text]:
            sd.text((x, base), ch, font=fnt, fill=255, anchor="ls", stroke_width=stroke)
            x += fnt.getlength(ch) + tracking_px
        im.paste(Image.new("RGBA", (W, H), tuple(stroke_fill) + (255,)), (0, 0), sm)
    if grad is not None:
        g0, g1 = grad_x if grad_x else (pad, pad + tw)
        xs = np.clip((np.arange(W) - g0) / max(1.0, g1 - g0), 0, 1)[:, None]
        c0 = np.array(grad[0], dtype=np.float32)[None, :]
        c1 = np.array(grad[1], dtype=np.float32)[None, :]
        row = (c0 + (c1 - c0) * xs).astype(np.uint8)  # (W,3)
        gim = np.repeat(row[None, :, :], H, axis=0)
        gimg = Image.fromarray(gim, "RGB").convert("RGBA")
        im.paste(gimg, (0, 0), mask)
    else:
        im.paste(Image.new("RGBA", (W, H), tuple(fill[:3]) + (255,)), (0, 0), mask)
    return im, base


# ---------------------------------------------------------------------------
# Shapes: gradient rrect, shadow, gradient border, cards
# ---------------------------------------------------------------------------
def _rr_mask(size: tuple[int, int], r: int, ss: int = 3) -> Image.Image:
    w, h = size
    big = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=r * ss, fill=255)
    return big.resize((w, h), Image.Resampling.LANCZOS)


def vgrad(size: tuple[int, int], top: tuple, bot: tuple, alpha: int = 255) -> Image.Image:
    w, h = size
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    c0 = np.array(top[:3], dtype=np.float32)[None, None, :]
    c1 = np.array(bot[:3], dtype=np.float32)[None, None, :]
    arr = (c0 + (c1 - c0) * t).astype(np.uint8)
    arr = np.repeat(arr, w, axis=1)
    im = Image.fromarray(arr, "RGB").convert("RGBA")
    im.putalpha(alpha)
    return im


def rrect_gradient(size: tuple[int, int], r: int, top: tuple, bot: tuple, alpha: int = 255) -> Image.Image:
    im = vgrad(size, top, bot, 255)
    m = _rr_mask(size, r)
    if alpha != 255:
        m = m.point(lambda v: int(v * alpha / 255))
    im.putalpha(m)
    return im


def gradient_border(size: tuple[int, int], r: int, width: int = 2, a0: float = 0.28, a1: float = 0.06) -> Image.Image:
    w, h = size
    outer = _rr_mask(size, r)
    inner = Image.new("L", size, 0)
    inner.paste(_rr_mask((w - 2 * width, h - 2 * width), max(1, r - width)), (width, width))
    ring = np.clip(np.array(outer, dtype=np.int16) - np.array(inner, dtype=np.int16), 0, 255).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    tt = (xx / max(1, w) + yy / max(1, h)) * 0.5
    alpha = (a0 + (a1 - a0) * tt) * ring
    im = np.zeros((h, w, 4), dtype=np.uint8)
    im[..., :3] = 255
    im[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(im, "RGBA")


def shadow_alpha(size: tuple[int, int], r: int, pad: int, blur: float, alpha: int, dy: int = 0) -> np.ndarray:
    """Float alpha map (0..1) of a blurred rounded-rect shadow on a (w+2pad, h+2pad) canvas."""
    w, h = size
    canvas = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    canvas.paste(_rr_mask(size, r).point(lambda v: int(v * alpha / 255)), (pad, pad + dy))
    canvas = canvas.filter(ImageFilter.GaussianBlur(blur))
    return np.array(canvas, dtype=np.float32) / 255.0


def elevated_card(
    w: int,
    h: int,
    r: int,
    fill_top: tuple = SURFACE_HI,
    fill_bot: tuple = SURFACE,
    fill_alpha: int = 235,
    sf: float = 1.0,
    top_accent: tuple | None = None,
) -> tuple[Image.Image, int]:
    """Card with drop + contact shadow, gradient fill, gradient border, inner highlight.
    Returns (RGBA image of size (w+2pad, h+2pad), pad)."""
    pad = int(70 * sf)
    sh1 = shadow_alpha((w, h), r, pad, 48 * sf / 2.2, 150, dy=int(28 * sf))
    sh2 = shadow_alpha((w, h), r, pad, 12 * sf / 2.2, 90, dy=int(6 * sf))
    sh = np.clip(1 - (1 - sh1) * (1 - sh2), 0, 1)
    canvas = np.zeros((h + 2 * pad, w + 2 * pad, 4), dtype=np.uint8)
    canvas[..., 3] = (sh * 255).astype(np.uint8)
    im = Image.fromarray(canvas, "RGBA")
    body = rrect_gradient((w, h), r, fill_top, fill_bot, fill_alpha)
    im.alpha_composite(body, (pad, pad))
    bw = max(1, int(round(2 * sf)))
    im.alpha_composite(gradient_border((w, h), r, bw), (pad, pad))
    d = ImageDraw.Draw(im)
    d.line([(pad + r, pad + 1), (pad + w - r, pad + 1)], fill=(255, 255, 255, 30), width=1)
    if top_accent:
        d.line([(pad + r + 4, pad + 2), (pad + w - r - 4, pad + 2)], fill=tuple(top_accent) + (255,), width=max(2, int(3 * sf)))
    return im, pad


def glow_add(size: tuple[int, int], color: tuple, alpha: float, blur: float, pad: int) -> np.ndarray:
    """Additive BGR glow map for a rect of `size` (canvas = size + 2*pad)."""
    w, h = size
    m = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    ImageDraw.Draw(m).rounded_rectangle([pad, pad, pad + w, pad + h], radius=min(w, h) // 6, fill=int(255 * alpha))
    a = np.array(m.filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32) / 255.0
    col = np.array(color[::-1], dtype=np.float32)[None, None, :]
    return np.clip(a[:, :, None] * col, 0, 255).astype(np.uint8)


def radial_glow_add(rx: int, ry: int, color: tuple, amp: float) -> np.ndarray:
    yy, xx = np.mgrid[-ry:ry + 1, -rx:rx + 1].astype(np.float32)
    r2 = (xx / rx) ** 2 + (yy / ry) ** 2
    e0 = math.exp(-4.5)
    g = np.clip((np.exp(-4.5 * r2) - e0) / (1 - e0), 0, 1) * amp
    col = np.array(color[::-1], dtype=np.float32)[None, None, :]
    return np.clip(g[:, :, None] * col, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Backdrop: gradient + glows + dot grid (vignette-masked) + grain + vignette
# ---------------------------------------------------------------------------
_BACKDROP_CACHE: dict[tuple[int, int], tuple[np.ndarray, int, int]] = {}


def backdrop_base(w: int, h: int) -> tuple[np.ndarray, int, int]:
    """Oversized (1.07x) backdrop so ambient drift is a cheap slice. Returns (img, margin_x, margin_y)."""
    key = (w, h)
    if key in _BACKDROP_CACHE:
        return _BACKDROP_CACHE[key]
    sf = w / 1920.0
    mx, my = int(round(w * 0.07)), int(round(h * 0.07))
    BW, BH = w + mx, h + my
    yy = np.linspace(0, 1, BH, dtype=np.float32)[:, None, None]
    c0 = np.array(BG0, dtype=np.float32)[None, None, :]
    c1 = np.array(BG1, dtype=np.float32)[None, None, :]
    img = np.repeat(c0 + (c1 - c0) * yy, BW, axis=1)  # (BH,BW,3) RGB float
    Y, X = np.mgrid[0:BH, 0:BW].astype(np.float32)

    def glow(cx, cy, rx, ry, col, amp):
        g = np.exp(-(((X - (cx * sf + mx / 2)) / (rx * sf)) ** 2 + ((Y - (cy * sf + my / 2)) / (ry * sf)) ** 2)) * amp
        col = np.array(col, dtype=np.float32)[None, None, :]
        return g[:, :, None] * (col - img)

    img += glow(1500, 250, 620, 470, BRAND, 0.17)
    img += glow(300, 950, 560, 400, (37, 99, 235), 0.14)
    # dot grid (2px dots, 48px pitch) masked by radial vignette
    pitch = max(12, int(round(48 * sf)))
    dots = np.zeros((BH, BW), dtype=np.float32)
    o = pitch // 2
    dots[o::pitch, o::pitch] = 1.0
    d2 = max(1, int(round(2 * sf)))
    if d2 > 1:
        dots = cv2.dilate(dots, np.ones((d2, d2), np.uint8))
    rn = np.sqrt(((X - BW / 2) / (BW / 2)) ** 2 + ((Y - BH / 2) / (BH / 2)) ** 2)
    vig_mask = np.clip(1.25 - rn, 0, 1)
    img += (dots * vig_mask * 0.075 * 255)[:, :, None]
    # grain kills banding after h264
    rng = np.random.default_rng(7)
    img += rng.normal(0, 2.4, (BH, BW, 1)).astype(np.float32)
    # corner vignette
    corner = 1.0 - 0.15 * np.clip((rn - 0.55) / 0.65, 0, 1) ** 1.4
    img *= corner[:, :, None]
    out = cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    _BACKDROP_CACHE[key] = (out, mx, my)
    return _BACKDROP_CACHE[key]


def backdrop_frame(w: int, h: int, t: float) -> np.ndarray:
    base, mx, my = backdrop_base(w, h)
    ox = int(round(mx * (0.5 + 0.5 * math.sin(2 * math.pi * t / 8.0))))
    oy = int(round(my * (0.5 + 0.5 * math.sin(2 * math.pi * t / 11.0 + 1.3))))
    return base[oy:oy + h, ox:ox + w].copy()


# ---------------------------------------------------------------------------
# Icons / strokes
# ---------------------------------------------------------------------------
def draw_check_pil(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, color: tuple, width: int) -> None:
    pts = [(cx - 0.42 * size, cy + 0.02 * size), (cx - 0.1 * size, cy + 0.34 * size), (cx + 0.46 * size, cy - 0.3 * size)]
    draw.line(pts, fill=tuple(color) + (255,), width=width, joint="curve")
    for p in (pts[0], pts[2]):
        draw.ellipse([p[0] - width / 2, p[1] - width / 2, p[0] + width / 2, p[1] + width / 2], fill=tuple(color) + (255,))


def draw_x_pil(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, color: tuple, width: int) -> None:
    d = 0.3 * size
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=tuple(color) + (255,), width=width)
    draw.line([(cx - d, cy + d), (cx + d, cy - d)], fill=tuple(color) + (255,), width=width)
    for p in ((cx - d, cy - d), (cx + d, cy + d), (cx - d, cy + d), (cx + d, cy - d)):
        draw.ellipse([p[0] - width / 2, p[1] - width / 2, p[0] + width / 2, p[1] + width / 2], fill=tuple(color) + (255,))


def _partial_polyline(pts: list[tuple[float, float]], p: float) -> list[tuple[float, float]]:
    segs = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    total = sum(segs)
    goal = total * clamp(p)
    out = [pts[0]]
    acc = 0.0
    for i, sl in enumerate(segs):
        if acc + sl <= goal:
            out.append(pts[i + 1])
            acc += sl
        else:
            f = (goal - acc) / max(1e-6, sl)
            out.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f))
            break
    return out


def cv_check(img: np.ndarray, cx: float, cy: float, size: float, p: float, color_rgb: tuple, thick: int) -> None:
    """Progressive check-mark draw-on (p in 0..1) straight onto img."""
    if p <= 0:
        return
    pts = [(cx - 0.42 * size, cy + 0.02 * size), (cx - 0.1 * size, cy + 0.34 * size), (cx + 0.46 * size, cy - 0.3 * size)]
    pp = _partial_polyline(pts, p)
    arr = np.array([[int(round(x * 16)), int(round(y * 16))] for x, y in pp], dtype=np.int32)
    cv2.polylines(img, [arr], False, tuple(color_rgb[::-1]), thick, cv2.LINE_AA, shift=4)


def cv_x(img: np.ndarray, cx: float, cy: float, size: float, p: float, color_rgb: tuple, thick: int) -> None:
    if p <= 0:
        return
    d = 0.3 * size
    col = tuple(color_rgb[::-1])
    p1 = clamp(p * 2.0)
    p2 = clamp(p * 2.0 - 1.0)
    def line(a, b, k):
        if k <= 0:
            return
        e = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        cv2.line(img, (int(round(a[0] * 16)), int(round(a[1] * 16))), (int(round(e[0] * 16)), int(round(e[1] * 16))), col, thick, cv2.LINE_AA, shift=4)
    line((cx - d, cy - d), (cx + d, cy + d), p1)
    line((cx - d, cy + d), (cx + d, cy - d), p2)


def cv_rrect_outline(img: np.ndarray, x0: int, y0: int, x1: int, y1: int, r: int, color_rgb: tuple, thick: int) -> None:
    col = tuple(color_rgb[::-1])
    r = max(1, min(r, (x1 - x0) // 2, (y1 - y0) // 2))
    L = cv2.LINE_AA
    cv2.line(img, (x0 + r, y0), (x1 - r, y0), col, thick, L)
    cv2.line(img, (x0 + r, y1), (x1 - r, y1), col, thick, L)
    cv2.line(img, (x0, y0 + r), (x0, y1 - r), col, thick, L)
    cv2.line(img, (x1, y0 + r), (x1, y1 - r), col, thick, L)
    cv2.ellipse(img, (x0 + r, y0 + r), (r, r), 0, 180, 270, col, thick, L)
    cv2.ellipse(img, (x1 - r, y0 + r), (r, r), 0, 270, 360, col, thick, L)
    cv2.ellipse(img, (x1 - r, y1 - r), (r, r), 0, 0, 90, col, thick, L)
    cv2.ellipse(img, (x0 + r, y1 - r), (r, r), 0, 90, 180, col, thick, L)


# ---------------------------------------------------------------------------
# Cursor + browser frame
# ---------------------------------------------------------------------------
def cursor_layer(size_px: int) -> tuple[dict[str, Any], tuple[int, int]]:
    """macOS-style arrow, supersampled. Returns (layer, (hotspot_x, hotspot_y))."""
    ss = 4
    base = 64 * ss
    im = Image.new("RGBA", (base, base), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pts = [(8, 4), (8, 46), (18, 37), (25, 52), (32, 49), (25, 35), (38, 35)]
    pts = [(x * ss, y * ss) for x, y in pts]
    d.polygon([(x + 3 * ss, y + 4 * ss) for x, y in pts], fill=(0, 0, 0, 110))
    d.polygon(pts, fill=(255, 255, 255, 255), outline=(10, 16, 30, 255), width=int(2.6 * ss))
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    tgt = max(16, int(size_px))
    im = im.resize((tgt, tgt), Image.Resampling.LANCZOS)
    layer, _, _ = pack_layer(im)
    return layer, (int(8 * tgt / 64), int(4 * tgt / 64))


def browser_frame_rgba(content_bgr: np.ndarray, w: int, h: int, url: str = "taxcleanza.com", radius: int = 20, chrome_h: int = 56, sf: float = 1.0) -> Image.Image:
    """Return an RGBA (w x h) browser window mockup: rounded corners, chrome bar, traffic dots, URL pill."""
    ch = int(chrome_h)
    content = cv2.resize(content_bgr, (w, h - ch), interpolation=cv2.INTER_AREA if content_bgr.shape[1] > w else cv2.INTER_CUBIC)
    rgb = cv2.cvtColor(content, cv2.COLOR_BGR2RGB)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ss = 2
    bar = Image.new("RGBA", (w * ss, ch * ss), CHROME_BG + (255,))
    bd = ImageDraw.Draw(bar)
    bd.line([(0, ch * ss - 1), (w * ss, ch * ss - 1)], fill=CHROME_LINE + (255,), width=ss)
    for i, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
        cx = (28 + 24 * i) * sf * ss
        cy = ch * ss / 2
        rr = 7 * sf * ss
        bd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col + (255,))
    pw, ph = int(min(w * 0.5, 720 * sf)) * ss, int(32 * sf) * ss
    px0, py0 = (w * ss - pw) // 2, (ch * ss - ph) // 2
    bd.rounded_rectangle([px0, py0, px0 + pw, py0 + ph], radius=ph // 2, fill=(15, 22, 38, 255))
    f = font(F_SEMI, int(18 * sf) * ss)
    tw = f.getlength(url)
    lock = int(14 * sf) * ss
    tx = px0 + (pw - tw - lock - 8 * ss) / 2 + lock + 8 * ss
    ty = py0 + ph / 2
    bd.text((tx, ty), url, font=f, fill=TEXT_2 + (255,), anchor="lm")
    lx = tx - lock - 6 * ss
    bd.rounded_rectangle([lx, ty - 3 * ss, lx + lock * 0.7, ty + lock * 0.5], radius=2 * ss, fill=TEXT_2 + (255,))
    bd.arc([lx + lock * 0.08, ty - lock * 0.55, lx + lock * 0.62, ty + lock * 0.1], 180, 360, fill=TEXT_2 + (255,), width=ss)
    bar = bar.resize((w, ch), Image.Resampling.LANCZOS)
    im.paste(bar, (0, 0))
    im.paste(Image.fromarray(rgb, "RGB").convert("RGBA"), (0, ch))
    im.putalpha(_rr_mask((w, h), radius).point(lambda v: v))
    ImageDraw.Draw(im)
    return im
