"""Premium motion-graphics compositor + YouTube thumbnail generator (v2).

Per scene it pre-renders tight cached layers once and then composes each frame with a few cv2
blits (slices / one warpAffine). Templates: hook_hero, ui_spotlight (browser-chrome framing,
zoom-to-region camera, bezier cursor, region dim/highlight), comparison_split, workflow_bento,
cta_endcard. In-scene transitions (wipe / whip / scale / match) are rendered inside each scene's
first frames from the previous scene's last frame, so lossless concat stays valid.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import ASSETS_DIR, CACHE_DIR, WEBSITE_DIR
from .gfx import *  # noqa: F401,F403  (tokens, easing, layers, text, shapes)
from .gfx import _rr_mask

TRANSITION_FRAMES = {"wipe": 12, "whip": 9, "scale": 12, "match": 6}

# ---------------------------------------------------------------------------
# assets
# ---------------------------------------------------------------------------
_SHOT_CACHE: dict[str, dict[str, Any]] = {}
_LOGO_CACHE: dict[int, dict[str, Any]] = {}


def _resolve_asset(rel_path: str) -> Path:
    p = Path(rel_path)
    if p.exists():
        return p
    for base in (CACHE_DIR / "site_shots", ASSETS_DIR, WEBSITE_DIR):
        if (base / rel_path).exists():
            return base / rel_path
    raise FileNotFoundError(f"Asset not found: {rel_path}")


def _load_shot(rel: str) -> dict[str, Any]:
    """Load a 2x-DPR screenshot plus a mip chain keyed by pixels-per-css-px."""
    path = _resolve_asset(rel)
    key = f"{path}:{path.stat().st_mtime_ns}"
    if key in _SHOT_CACHE:
        return _SHOT_CACHE[key]
    raw = cv2.imread(str(path))
    if raw is None:
        raise RuntimeError(f"Cannot read {path}")
    k_hi = raw.shape[1] / 1920.0
    one = cv2.resize(raw, (1920, 1080), interpolation=cv2.INTER_AREA) if raw.shape[1] != 1920 else raw
    half = cv2.resize(one, (960, 540), interpolation=cv2.INTER_AREA)
    levels = [(0.5, half), (1.0, one)]
    if k_hi > 1.05:
        levels.append((k_hi, raw))
    _SHOT_CACHE.clear() if len(_SHOT_CACHE) > 14 else None
    _SHOT_CACHE[key] = {"levels": levels, "kmax": levels[-1][0]}
    return _SHOT_CACHE[key]


def warp_region(shot: dict[str, Any], cx: float, cy: float, wd: float, ow: int, oh: int):
    """Render css-space region (center cx,cy, width wd) into an ow x oh BGR image.
    Returns (img, s, left, top) with s = output px per css px."""
    wd = min(wd, 1920.0, 1080.0 * ow / oh)
    s = ow / wd
    ht = oh / s
    cx = clamp(cx, wd / 2.0, 1920.0 - wd / 2.0)
    cy = clamp(cy, ht / 2.0, 1080.0 - ht / 2.0)
    k, img = shot["levels"][-1]
    for kk, im in shot["levels"]:
        if kk >= s * 0.98:
            k, img = kk, im
            break
    left, top = cx - wd / 2.0, cy - ht / 2.0
    M = np.float32([[s / k, 0, -left * s], [0, s / k, -top * s]])
    out = cv2.warpAffine(img, M, (ow, oh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out, s, left, top


def _site_logo_pil(size_px: int) -> Image.Image:
    """Draw the live website TC. rounded-square brand mark (#061326 fill, white TC, #10b981 dot)."""
    im = Image.new("RGBA", (size_px, size_px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = max(4, int(round(size_px * 0.25)))
    bw = max(1, int(round(size_px * 0.03)))
    d.rounded_rectangle([0, 0, size_px - 1, size_px - 1], radius=rad, fill=(6, 19, 38, 255), outline=(16, 185, 129, 175), width=bw)
    f = font(F_BLACK, max(10, int(round(size_px * 0.45))))
    w_tc = f.getlength("TC")
    w_dot = f.getlength(".")
    tot = w_tc + w_dot
    x0 = (size_px - tot) / 2.0
    cy = size_px * 0.50
    d.text((x0, cy), "TC", font=f, fill=(255, 255, 255, 255), anchor="lm")
    d.text((x0 + w_tc, cy), ".", font=f, fill=(16, 185, 129, 255), anchor="lm")
    return im


def _logo_layer(size_px: int) -> dict[str, Any]:
    if size_px in _LOGO_CACHE:
        return _LOGO_CACHE[size_px]
    im = _site_logo_pil(size_px)
    _LOGO_CACHE[size_px] = pack_layer(im)[0]
    return _LOGO_CACHE[size_px]


# ---------------------------------------------------------------------------
# context + small helpers
# ---------------------------------------------------------------------------
class _Ctx:
    def __init__(self, scene, w, h, fps, dur, cues, p0, p1, prev_last):
        self.scene, self.w, self.h, self.fps, self.dur = scene, w, h, fps, dur
        self.cues, self.p0, self.p1, self.prev_last = cues, p0, p1, prev_last
        self.sf = w / 1920.0
        self.n_frames = max(1, int(round(dur * fps)))
        self.payload = scene.get("payload", {})
        self.meta: dict[str, Any] = {}

    def S(self, v: float) -> int:
        return int(round(v * self.sf))

    def F(self, path: str, size: float):
        return font(path, self.S(size))


def draw_tracked(draw: ImageDraw.ImageDraw, x: float, y_base: float, text: str, fnt, fill: tuple, tracking_px: float) -> float:
    for ch in text:
        draw.text((x, y_base), ch, font=fnt, fill=tuple(fill[:3]) + (255,), anchor="ls")
        x += fnt.getlength(ch) + tracking_px
    return x


def _blank(w: int, h: int) -> Image.Image:
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def _text_layer(text: str, fnt, fill=TEXT, tracking_px: float = 0.0, **kw) -> tuple[dict[str, Any], int, int]:
    """Packed single-line text layer. Returns (layer, base_y, pad)."""
    pad = kw.pop("pad", 8)
    im, base = text_image(text, fnt, fill, tracking_px, pad=pad, **kw)
    return pack_layer(im)[0], base, pad


def _label_layer(ctx: _Ctx, text: str, color=BRAND_HI, size: float = 22, dot: bool = True, line: bool = False):
    """ALL-CAPS label (+0.12em tracking) with optional dot."""
    f = ctx.F(F_SEMI, size)
    tr = 0.12 * f.size
    t = text.upper()
    tw = int(text_w(f, t, tr))
    asc, desc = f.getmetrics()
    pad = ctx.S(6)
    lead = 0
    if dot:
        lead = ctx.S(size * 0.9)
    if line:
        lead = ctx.S(52)
    im = _blank(tw + lead + 2 * pad, asc + desc + 2 * pad)
    d = ImageDraw.Draw(im)
    cy = pad + asc * 0.55
    if dot:
        r = ctx.S(5)
        d.ellipse([pad + r, cy - r, pad + 3 * r, cy + r], fill=tuple(color) + (255,))
    if line:
        d.line([(pad, cy), (pad + ctx.S(40), cy)], fill=tuple(color) + (255,), width=max(2, ctx.S(3)))
    draw_tracked(d, pad + lead, pad + asc, t, f, color, tr)
    return pack_layer(im)[0]


def _pill_outline(ctx: _Ctx, text: str, tone: str = "ok", size: float = 24, hairline: bool = True):
    f = ctx.F(F_SEMI, size)
    asc, desc = f.getmetrics()
    padx, pady = ctx.S(26), ctx.S(14)
    dot = ctx.S(26)
    tw = int(text_w(f, text))
    W, H = tw + padx * 2 + dot, asc + desc + pady * 2
    ss = 2
    big = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    col = BAD if tone == "alert" else BRAND_HI
    d.rounded_rectangle([1, 1, W * ss - 2, H * ss - 2], radius=H * ss // 2, fill=(255, 255, 255, 12), outline=(255, 255, 255, 56), width=ss * 2)
    cy = H * ss / 2
    r = ctx.S(6) * ss
    cx = (padx + ctx.S(6)) * ss
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tuple(col) + (255,))
    im = big.resize((W, H), Image.Resampling.LANCZOS)
    ImageDraw.Draw(im).text((padx + dot, H / 2), text, font=f, fill=TEXT + (255,), anchor="lm")
    return pack_layer(im)[0]


_NUM_CACHE: dict[tuple, dict[str, Any]] = {}


def _num_layer(ctx: _Ctx, text: str, size: float, fnt_path=F_MONO, fill=BRAND_HI) -> dict[str, Any]:
    key = (ctx.w, text, size, fnt_path, tuple(fill))
    if key not in _NUM_CACHE:
        _NUM_CACHE[key] = _text_layer(text, ctx.F(fnt_path, size), fill, pad=ctx.S(6))[0]
    return _NUM_CACHE[key]


def _merge_cues(cues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge caption fragments into whole phrases (>=1.5s, <=62 chars, break on sentences)."""
    out: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for c in cues:
        c = {"start": float(c["start"]), "end": float(c["end"]), "text": str(c["text"]).strip()}
        if not c["text"]:
            continue
        if cur is None:
            cur = c
            continue
        joined = cur["text"] + " " + c["text"]
        last = cur["text"][-1]
        sentence_end = last in ".?!"
        clause_end = last in ",;:" and len(cur["text"]) >= 28
        if len(joined) <= 62 and not sentence_end and not clause_end:
            cur["text"], cur["end"] = joined, c["end"]
        elif len(joined) <= 62 and sentence_end and (cur["end"] - cur["start"]) < 1.0:
            cur["text"], cur["end"] = joined, c["end"]
        else:
            out.append(cur)
            cur = c
    if cur:
        out.append(cur)
    for i in range(len(out) - 1):  # hold until the next phrase to avoid flicker
        if out[i + 1]["start"] - out[i]["end"] < 0.45:
            out[i]["end"] = out[i + 1]["start"]
    return out


_HL_RE = re.compile(r"^[\(\"']?(R|\$)?\d")


def _caption_layer(ctx: _Ctx, text: str, hl_words: set[str], max_w: int):
    S = ctx.S
    f = ctx.F(F_SEMI, 38)
    lines = balanced_wrap(text, f, S(max_w) - S(80))
    lines = lines[:2]
    asc, desc = f.getmetrics()
    lh = int(f.size * 1.28)
    bar_h = S(84) if len(lines) == 1 else S(84) + lh
    bar_w = int(max(text_w(f, ln) for ln in lines)) + S(84)
    bar_w = min(bar_w, S(max_w))
    pad = S(6)
    im = _blank(bar_w + 2 * pad, bar_h + 2 * pad)
    shape = _rr_mask((bar_w, bar_h), S(22))
    fill = Image.new("RGBA", (bar_w, bar_h), (5, 8, 15, 184))
    fill.putalpha(shape.point(lambda v: int(v * 184 / 255)))
    im.alpha_composite(fill, (pad, pad))
    d = ImageDraw.Draw(im)
    d.line([(pad + S(22), pad + 1), (pad + bar_w - S(22), pad + 1)], fill=(255, 255, 255, 38), width=max(1, S(1.5)))
    block_h = lh * len(lines)
    y = pad + (bar_h - block_h) / 2 + (lh - (asc + desc)) / 2 + asc
    for ln in lines:
        words = ln.split()
        widths = [f.getlength(wd) for wd in words]
        sp = f.getlength(" ")
        total = sum(widths) + sp * (len(words) - 1)
        x = pad + (bar_w - total) / 2
        for wd, ww in zip(words, widths):
            key = wd.strip(".,;:!?\"'()").lower()
            col = BRAND_HI if (key in hl_words or _HL_RE.match(wd)) else TEXT
            d.text((x, y), wd, font=f, fill=tuple(col) + (255,), anchor="ls")
            x += ww + sp
        y += lh
    layer = pack_layer(im)[0]
    m = np.array(shape, dtype=np.uint8)
    mask3 = cv2.merge([m, m, m])
    return {"layer": layer, "mask": mask3, "inv": 255 - mask3, "pad": pad, "bw": bar_w, "bh": bar_h}


def _frost(frame: np.ndarray, cap: dict[str, Any], x: int, y: int, op: float) -> None:
    """Frosted-glass backdrop blur under the caption bar (blur at 1/5 res, rounded-masked)."""
    bw, bh = cap["bw"], cap["bh"]
    H, W = frame.shape[:2]
    if x < 0 or y < 0 or x + bw > W or y + bh > H:
        return
    roi = frame[y:y + bh, x:x + bw]
    small = cv2.resize(roi, (max(2, bw // 5), max(2, bh // 5)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 2.6)
    big = cv2.resize(small, (bw, bh), interpolation=cv2.INTER_LINEAR)
    m = cap["mask"] if op >= 0.99 else cv2.convertScaleAbs(cap["mask"], alpha=op)
    inv = cap["inv"] if op >= 0.99 else 255 - m
    roi[:] = cv2.add(cv2.multiply(roi, inv, scale=1 / 255.0), cv2.multiply(big, m, scale=1 / 255.0))


# ---------------------------------------------------------------------------
# transitions (rendered inside the scene's first frames)
# ---------------------------------------------------------------------------
def apply_transition(kind: str, idx: int, frame: np.ndarray, prev: np.ndarray, sf: float) -> np.ndarray:
    n = TRANSITION_FRAMES.get(kind, 0)
    if n == 0 or idx >= n or prev is None or prev.shape != frame.shape:
        return frame
    h, w = frame.shape[:2]
    u = (idx + 1) / float(n)
    if kind == "wipe":
        e = out_expo(u)
        bw = 110 * sf * 1.6
        xb = -bw + e * (w + bw * 2 + 0.3 * h)
        Y, X = np.mgrid[0:h, 0:w].astype(np.float32)
        bnd = xb + (Y - h / 2) * 0.30
        new_m = (X < bnd)[:, :, None]
        out = np.where(new_m, frame, prev)
        d = X - bnd
        band = ((d >= 0) & (d < bw))
        if band.any():
            k = np.clip(1.0 - d / bw, 0, 1) ** 1.6 * band
            k = (k * 0.92)[:, :, None]
            col = np.array(BRAND_HI[::-1], dtype=np.float32)[None, None, :]
            out = np.clip(out.astype(np.float32) * (1 - k) + col * k, 0, 255).astype(np.uint8)
        return out
    if kind == "whip":
        e = out_expo(u)
        off = int(round(e * w))
        out = np.empty_like(frame)
        if off < w:
            out[:, : w - off] = prev[:, off:]
        out[:, max(0, w - off):] = frame[:, : off]
        if 0 < off < w:
            k = int(60 * sf * math.sin(math.pi * clamp(u))) | 1
            if k > 3:
                out = cv2.blur(out, (k, 1))
        return out
    if kind == "scale":
        e = in_out_quart(u)
        s = 1.0 + 0.16 * e
        M = np.float32([[s, 0, w / 2 * (1 - s)], [0, s, h / 2 * (1 - s)]])
        pw = cv2.warpAffine(prev, M, (w, h), flags=cv2.INTER_LINEAR)
        return cv2.addWeighted(frame, e, pw, 1 - e, 0)
    if kind == "match":
        e = smoothstep5(u)
        return cv2.addWeighted(frame, e, prev, 1 - e, 0)
    return frame


# ---------------------------------------------------------------------------
# template: ui_spotlight
# ---------------------------------------------------------------------------
def _callout_layer(ctx: _Ctx, spec: dict[str, Any], width: int = 400):
    S = ctx.S
    f_lab, f_t, f_b = ctx.F(F_SEMI, 22), ctx.F(F_BOLD, 40), ctx.F(F_REG, 26)
    f_k = ctx.F(F_MONO, 22)
    accent = tuple(spec.get("accent", BRAND))
    pad = S(30)
    inner = S(width) - 2 * pad
    badge = spec.get("badge", "").upper()
    lab_sz = 22
    while lab_sz > 15 and text_w(f_lab, badge, 0.12 * f_lab.size) + S(26) > inner:  # long badges shrink to fit
        lab_sz -= 1
        f_lab = ctx.F(F_SEMI, lab_sz)
    t_lines = balanced_wrap(spec["title"], f_t, inner)[:3]
    b_lines = wrap_lines(spec.get("body", spec.get("subtitle", "")), f_b, inner)[:4]
    key = spec.get("key", spec.get("shortcut"))
    lh_t, lh_b = S(48), S(37)
    H = pad + S(30) + S(14) + len(t_lines) * lh_t + (S(10) + len(b_lines) * lh_b if b_lines else 0) + (S(62) if key else 0) + pad
    card, cpad = elevated_card(S(width), H, S(28), sf=ctx.sf, top_accent=accent)
    d = ImageDraw.Draw(card)
    x = cpad + pad
    y = cpad + pad + S(20)
    r = S(5)
    d.ellipse([x, y - S(11) - r, x + 2 * r, y - S(11) + r], fill=tuple(BRAND_HI) + (255,))
    draw_tracked(d, x + S(24), y, badge, f_lab, BRAND_HI, 0.12 * f_lab.size)
    y += S(14)
    for ln in t_lines:
        y += lh_t
        d.text((x, y - S(10)), ln, font=f_t, fill=TEXT + (255,), anchor="ls")
    y -= S(0)
    if b_lines:
        y += S(10)
        for ln in b_lines:
            y += lh_b
            d.text((x, y - S(10)), ln, font=f_b, fill=TEXT_2 + (255,), anchor="ls")
    if key:
        y += S(14)
        kw = int(text_w(f_k, key)) + S(32)
        kh = S(40)
        d.rounded_rectangle([x, y, x + kw, y + kh], radius=S(8), fill=(11, 18, 32, 255), outline=(43, 55, 80, 255), width=1)
        d.line([(x + S(8), y + kh), (x + kw - S(8), y + kh)], fill=(43, 55, 80, 255), width=max(2, S(3)))
        d.text((x + S(16), y + kh / 2 + S(1)), key, font=f_k, fill=TEXT + (255,), anchor="lm")
    return pack_layer(card)[0], cpad, H


def _bezier(p0, p1, p2, p3, t):
    u = 1 - t
    return (
        u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
        u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1],
    )


def _build_ui_spotlight(ctx: _Ctx):
    S, sf, w, h, fps, dur = ctx.S, ctx.sf, ctx.w, ctx.h, ctx.fps, ctx.dur
    payload = ctx.payload
    shot = _load_shot(payload["screenshot"])
    shots: list[dict[str, Any]] = payload["shots"]
    WIN_X, WIN_Y, WIN_W, WIN_H, CHROME = 90, 118, 1280, 760, 56
    wx, wy, ww, wh, chh = S(WIN_X), S(WIN_Y), S(WIN_W), S(WIN_H), S(CHROME)
    cx0, cy0, cw, chp = wx, wy + chh, ww, wh - chh
    rad = S(20)

    # --- static window dressing -------------------------------------------
    pad = S(110)
    gpad = S(160)
    sh1 = shadow_alpha((ww, wh), rad, pad, S(26), 170, dy=S(28))
    sh2 = shadow_alpha((ww, wh), rad, pad, S(6), 110, dy=S(6))
    sh_inv = (255 * (1 - np.clip(1 - (1 - sh1) * (1 - sh2), 0, 1))).astype(np.uint8)
    sh_inv = cv2.merge([sh_inv, sh_inv, sh_inv])
    glow = glow_add((ww, wh), BRAND, 0.55, S(46), gpad)

    def _strips(arr, p_):  # only the ring outside the window: the interior is overwritten by content
        Hh, Ww = arr.shape[:2]
        return [(0, p_, 0, Ww), (p_ + wh, Hh, 0, Ww), (p_, p_ + wh, 0, p_), (p_, p_ + wh, p_ + ww, Ww)]

    sh_strips, gl_strips = _strips(sh_inv, pad), _strips(glow, gpad)
    blank = np.full((wh - chh, ww, 3), (60, 60, 60), np.uint8)
    chrome_full = browser_frame_rgba(blank, ww, wh, "taxcleanza.com", radius=rad, chrome_h=chh, sf=sf)
    chrome_layer = pack_layer(chrome_full.crop((0, 0, ww, chh)))[0]
    yy, xx = np.mgrid[0:chp, 0:cw].astype(np.float32)
    edge_d = np.minimum(np.minimum(xx, cw - 1 - xx), np.minimum(yy, chp - 1 - yy))
    band = S(70)
    edge_k = 0.97 - 0.12 * np.clip((band - edge_d) / band, 0, 1) ** 1.5
    edge_mul = cv2.merge([(edge_k * 255).astype(np.uint8)] * 3)
    m_full = np.array(_rr_mask((ww, wh), rad), dtype=np.uint8)
    cm_l = m_full[wh - rad:, :rad]
    cm_r = m_full[wh - rad:, ww - rad:]
    cm_l3, cm_r3 = cv2.merge([cm_l] * 3).astype(np.uint16), cv2.merge([cm_r] * 3).astype(np.uint16)

    # --- timeline ----------------------------------------------------------
    n = len(shots)
    wts = [float(s_.get("w", 1.0)) for s_ in shots]
    tot = sum(wts)
    starts, acc = [], 0.0
    for wgt in wts:
        starts.append(acc / tot * dur)
        acc += wgt
    ends = starts[1:] + [dur]
    cam_in = payload.get("cam_in") or [960, 540, 1920]
    kfs: list[tuple[float, float, float, float, float]] = []  # (t, cx, cy, wd, move_dur)
    for i, sh in enumerate(shots):
        r = sh["region"]
        L = ends[i] - starts[i]
        n_sub = max(1, math.ceil(L / 3.1))
        hl = sh.get("hl")
        for k in range(n_sub):
            tk = starts[i] + k * L / n_sub
            if k % 2 == 0:
                cx, cy, wd = r
            else:
                if hl:
                    tc = (hl[0] + hl[2] / 2, hl[1] + hl[3] / 2)
                    wd = max(r[2] * 0.76, (hl[2] + 60) * 1.0)
                    if wd >= r[2] * 0.96:
                        wd = r[2] * 0.9
                    cx, cy = r[0] * 0.35 + tc[0] * 0.65, r[1] * 0.35 + tc[1] * 0.65
                else:
                    wd, cx, cy = r[2] * 0.84, r[0], r[1]
            md = 1.0 if (i == 0 and k == 0) else min(0.75, L / n_sub * 0.6)
            kfs.append((tk, cx, cy, wd, md))
    state = {"prev_warp": None, "prev_idx": -5}

    def cam(t: float):
        cur = 0
        for k, kf in enumerate(kfs):
            if t >= kf[0] - 1e-9:
                cur = k
        kf = kfs[cur]
        p0 = (kfs[cur - 1][1], kfs[cur - 1][2], kfs[cur - 1][3]) if cur > 0 else tuple(cam_in)
        e = in_out_quart((t - kf[0]) / kf[4])
        wd = math.exp(lerp(math.log(p0[2]), math.log(kf[3]), e))
        cxx, cyy = lerp(p0[0], kf[1], e), lerp(p0[1], kf[2], e)
        wd /= 1.0 + 0.07 * (1.0 - out_expo(t / 0.5))  # arrival push
        wd *= 1.0 + 0.010 * math.sin(2 * math.pi * t / 6.0)
        cxx += 7 * math.sin(2 * math.pi * t / 7.0)
        cyy += 4 * math.sin(2 * math.pi * t / 9.0 + 1.0)
        return cxx, cyy, wd

    # --- callouts ----------------------------------------------------------
    cal_x = S(1416)
    callouts: list[dict[str, Any] | None] = []
    for i, sh in enumerate(shots):
        spec = sh.get("callout")
        if not spec:
            callouts.append(None)
            continue
        lay, cpad, H = _callout_layer(ctx, spec)
        step = spec.get("step") or payload.get("step")
        step_layer = None
        if step:
            step_layer = _text_layer(str(step), ctx.F(F_BLACK, 96), (255, 255, 255), pad=S(6), stroke=0)[0]
        top = int(S(WIN_Y + WIN_H / 2) - H / 2)
        if step_layer is not None:
            top = max(top, S(150) + step_layer["h"] - S(10))
        callouts.append({"layer": lay, "pad": cpad, "H": H, "top": top, "step": step_layer, "t_in": starts[i] + 0.2, "i": i})
    for i, c in enumerate(callouts):
        if c is None:
            continue
        nxt = next((j for j in range(i + 1, n) if callouts[j] is not None), None)
        c["t_out"] = (starts[nxt] + 0.12) if nxt is not None else None

    # --- cursor segments ---------------------------------------------------
    cur_layers = {}
    for key, sc_ in (("n", 1.0), ("dn", 0.86), ("up", 1.08)):
        cur_layers[key] = cursor_layer(S(54 * sc_))
    segs: list[dict[str, Any]] = []
    for i, sh in enumerate(shots):
        c = sh.get("cursor")
        if not c:
            continue
        p0, p3 = tuple(c["from"]), tuple(c["to"])
        dist = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
        mv = clamp(dist / 1500.0, 0.5, 0.95)
        click = starts[i] + max(float(c.get("click", 1.6)), 0.55 + mv)
        click = min(click, ends[i] - 0.1) if ends[i] - starts[i] > 1.2 else click
        t_arr = click - 0.22
        t0 = t_arr - mv
        nx, ny = -(p3[1] - p0[1]), (p3[0] - p0[0])
        nl = math.hypot(nx, ny) or 1.0
        sgn = 1 if len(segs) % 2 == 0 else -1
        off = 0.11 * dist * sgn
        p1 = (p0[0] + (p3[0] - p0[0]) * 0.33 + nx / nl * off, p0[1] + (p3[1] - p0[1]) * 0.33 + ny / nl * off)
        p2 = (p0[0] + (p3[0] - p0[0]) * 0.72 + nx / nl * off * 0.55, p0[1] + (p3[1] - p0[1]) * 0.72 + ny / nl * off * 0.55)
        segs.append({"p0": p0, "p1": p1, "p2": p2, "p3": p3, "t_sp": t0 - 0.3, "t0": t0, "t_arr": t_arr, "click": click, "dir": ((p3[0] - p0[0]) / (dist or 1), (p3[1] - p0[1]) / (dist or 1))})
    ctx.meta["clicks"] = [sg["click"] for sg in segs]

    def cursor_at(t: float):
        sg = None
        for s_ in segs:
            if t >= s_["t_sp"]:
                sg = s_
        if sg is None:
            return None
        alpha = out_quart((t - sg["t_sp"]) / 0.22)
        if t < sg["t0"]:
            pos = sg["p0"]
        elif t < sg["t_arr"]:
            e = in_out_quart((t - sg["t0"]) / max(1e-3, sg["t_arr"] - sg["t0"]))
            pos = _bezier(sg["p0"], sg["p1"], sg["p2"], sg["p3"], e)
        else:
            v = clamp((t - sg["t_arr"]) / 0.2)
            bump = 6.0 * math.sin(math.pi * v)
            pos = (sg["p3"][0] + sg["dir"][0] * bump, sg["p3"][1] + sg["dir"][1] * bump)
            pos = (pos[0] + 1.2 * math.sin(2 * math.pi * 2 * t), pos[1] + 1.2 * math.cos(2 * math.pi * 2 * t))
        dt = t - sg["click"]
        if -0.17 <= dt < 0:
            st = "up"
        elif 0 <= dt < 0.1:
            st = "dn"
        else:
            st = "n"
        return pos, st, alpha, sg

    # --- highlights / checks -------------------------------------------------
    hls = []
    for i, sh in enumerate(shots):
        if sh.get("hl"):
            t_a = starts[i] + float(sh.get("hl_at", 0.7))
            t_b = (ends[i] - 0.05) if i < n - 1 else dur + 1.0
            hls.append({"rect": sh["hl"], "t_a": t_a, "t_b": t_b})
    checks = [{"at": sh["check"]["at"], "t": starts[i] + float(sh["check"].get("t", 1.5))} for i, sh in enumerate(shots) if sh.get("check")]
    ctx.meta["ticks"] = [hl_["t_a"] for hl_ in hls]
    ctx.meta["chimes"] = [c_["t"] for c_ in checks]

    def render_frame(idx: int) -> np.ndarray:
        t = idx / fps
        frame = backdrop_frame(w, h, t)
        glow_gain = 0.85 + 0.15 * math.sin(2 * math.pi * t / 5.0)
        for (sy0, sy1, sx0, sx1) in sh_strips:
            blit_mul(frame, sh_inv[sy0:sy1, sx0:sx1], wx - pad + sx0, wy - pad + sy0)
        for (sy0, sy1, sx0, sx1) in gl_strips:
            blit_add(frame, glow[sy0:sy1, sx0:sx1], wx - gpad + sx0, wy - gpad + sy0, glow_gain)
        cxx, cyy, wd = cam(t)
        warped, s, left, top = warp_region(shot, cxx, cyy, wd, cw, chp)
        # recompute actual left/top after clamping (warp_region clamps)
        wdc = min(wd, 1920.0, 1080.0 * cw / chp)
        htc = chp / (cw / wdc)
        cxc = clamp(cxx, wdc / 2, 1920 - wdc / 2)
        cyc = clamp(cyy, htc / 2, 1080 - htc / 2)
        s = cw / wdc
        left, top = cxc - wdc / 2, cyc - htc / 2
        pw = state["prev_warp"]
        if pw is not None and state["prev_idx"] == idx - 1:
            # motion-blur illusion on fast camera moves
            dt = 1.0 / fps
            c2 = cam(t - dt)
            speed = abs(math.log(max(1e-3, wd) / max(1e-3, c2[2]))) / dt + math.hypot(cxx - c2[0], cyy - c2[1]) * s / (cw * 1.5 * dt)
            if speed > 2.2:
                mix = min(0.12, 0.03 + 0.02 * speed)
                content_src = cv2.addWeighted(warped, 1 - mix, pw, mix, 0)
            else:
                content_src = warped
        else:
            content_src = warped
        state["prev_warp"], state["prev_idx"] = warped, idx
        content = cv2.multiply(content_src, edge_mul, scale=1 / 255.0)

        def P(x, y):  # css -> content px
            return int(round((x - left) * s)), int(round((y - top) * s))

        # region dim + outline
        for hl in hls:
            a_p = out_expo((t - hl["t_a"]) / (12 / fps)) * (1.0 - in_out_quart((t - (hl["t_b"] - 10 / fps)) / (10 / fps)))
            if a_p <= 0.01:
                continue
            rx, ry, rw, rh = hl["rect"]
            x0_, y0_ = P(rx - 10, ry - 8)
            x1_, y1_ = P(rx + rw + 10, ry + rh + 8)
            x0c, y0c, x1c, y1c = max(0, x0_), max(0, y0_), min(cw, x1_), min(chp, y1_)
            if x1c <= x0c or y1c <= y0c:
                continue
            k = 1.0 - 0.52 * a_p
            for (ax, ay, bx, by) in ((0, 0, cw, y0c), (0, y1c, cw, chp), (0, y0c, x0c, y1c), (x1c, y0c, cw, y1c)):
                if bx > ax and by > ay:
                    sub = content[ay:by, ax:bx]
                    sub[:] = cv2.convertScaleAbs(sub, alpha=k)
            pm = S(16)
            rx0, ry0, rx1, ry1 = max(0, x0_ - pm), max(0, y0_ - pm), min(cw, x1_ + pm), min(chp, y1_ + pm)
            roi = content[ry0:ry1, rx0:rx1]
            ov = roi.copy()
            cv_rrect_outline(ov, x0_ - rx0, y0_ - ry0, x1_ - rx0, y1_ - ry0, S(14), BRAND_HI, max(2, S(9)))
            cv2.addWeighted(ov, 0.22 * a_p, roi, 1 - 0.22 * a_p, 0, roi)
            ov = roi.copy()
            cv_rrect_outline(ov, x0_ - rx0, y0_ - ry0, x1_ - rx0, y1_ - ry0, S(14), BRAND, max(2, S(3)))
            cv2.addWeighted(ov, a_p, roi, 1 - a_p, 0, roi)

        # animated check
        for ck in checks:
            tt = t - ck["t"]
            if tt < 0:
                continue
            px, py = P(*ck["at"])
            rr = S(30) * out_back(tt / 0.25, 1.7)
            if rr > 1 and -rr < px < cw + rr and -rr < py < chp + rr:
                cv2.circle(content, (px, py), int(rr), BRAND[::-1], -1, cv2.LINE_AA)
                cv_check(content, px, py, S(36), out_expo((tt - 0.1) / 0.4), (255, 255, 255), max(2, S(6)))

        # cursor + click effects
        cs = cursor_at(t)
        if cs is not None:
            pos, st, alpha, sg = cs
            px, py = P(*pos)
            dtc = t - sg["click"]
            if dtc >= 0:
                tx, ty = P(*sg["p3"])
                for dly, rmax, dd in ((0.0, 52, 0.6), (0.1, 82, 0.8)):
                    q = (dtc - dly) / dd
                    if 0 <= q <= 1:
                        rad_ = S(8 + (rmax - 8) * out_expo(q))
                        a_ = 0.9 * (1 - q)
                        pm = rad_ + 8
                        rx0, ry0, rx1, ry1 = max(0, tx - pm), max(0, ty - pm), min(cw, tx + pm), min(chp, ty + pm)
                        if rx1 > rx0 and ry1 > ry0:
                            roi = content[ry0:ry1, rx0:rx1]
                            ov = roi.copy()
                            cv2.circle(ov, (tx - rx0, ty - ry0), rad_, BRAND[::-1], max(2, S(4)), cv2.LINE_AA)
                            cv2.addWeighted(ov, a_, roi, 1 - a_, 0, roi)
                if dtc < 0.07:
                    pm = S(70)
                    rx0, ry0, rx1, ry1 = max(0, tx - pm), max(0, ty - pm), min(cw, tx + pm), min(chp, ty + pm)
                    if rx1 > rx0 and ry1 > ry0:
                        roi = content[ry0:ry1, rx0:rx1]
                        roi[:] = cv2.addWeighted(roi, 0.82, np.full_like(roi, 255), 0.18, 0)
            lay, (hx, hy) = cur_layers[st]
            blit(content, lay, px - hx, py - hy, opacity=alpha)

        frame[cy0:cy0 + chp, cx0:cx0 + cw]  # bounds check
        pl = frame[cy0 + chp - rad:cy0 + chp, cx0:cx0 + rad].copy()
        pr = frame[cy0 + chp - rad:cy0 + chp, cx0 + cw - rad:cx0 + cw].copy()
        frame[cy0:cy0 + chp, cx0:cx0 + cw] = content
        for (patch_old, xs, m3) in ((pl, cx0, cm_l3), (pr, cx0 + cw - rad, cm_r3)):
            cur_p = frame[cy0 + chp - rad:cy0 + chp, xs:xs + rad]
            cur_p[:] = ((cur_p.astype(np.uint16) * m3 + patch_old.astype(np.uint16) * (255 - m3)) >> 8).astype(np.uint8)
        blit(frame, chrome_layer, wx, wy)
        cv_rrect_outline(frame, wx, wy, wx + ww - 1, wy + wh - 1, rad, (62, 74, 98), max(1, S(1.5)))

        # callouts (right rail) + connector
        for c in callouts:
            if c is None:
                continue
            p_in = spring((t - c["t_in"]) / 0.55)
            op = fade(t, c["t_in"], 0.45)
            xo = S(40) * (1 - p_in)
            if c["t_out"] is not None:
                q = in_out_quart((t - (c["t_out"] - 0.34)) / 0.22)
                op *= 1 - q
                xo += S(26) * q
            if op <= 0.02:
                continue
            x = int(cal_x - c["pad"] + xo)
            blit(frame, c["layer"], x, c["top"] - c["pad"], opacity=op)
            if c["step"] is not None:
                blit(frame, c["step"], cal_x - S(8) + int(xo), c["top"] - c["step"]["h"] + S(6), opacity=0.14 * op)
            # connector from card to highlighted rect
            sh = shots[c["i"]]
            if sh.get("hl") and op > 0.3:
                hl = next((q_ for q_ in hls if q_["rect"] == sh["hl"]), None)
                if hl is not None:
                    a_p = out_expo((t - hl["t_a"]) / (12 / fps))
                    rx, ry, rw_, rh_ = sh["hl"]
                    ex, ey = P(rx + rw_ + 10, ry + rh_ / 2)
                    ex, ey = cx0 + ex, cy0 + ey
                    sx_, sy_ = x + c["pad"] - S(2), c["top"] + c["H"] // 2
                    if cx0 < ex < cx0 + cw and (sx_ - ex) < S(400) and cy0 < ey < cy0 + chp and a_p > 0.05:
                        mx = int(sx_ + (ex - sx_) * a_p)
                        my = int(sy_ + (ey - sy_) * a_p)
                        ov = frame[min(sy_, ey) - 8:max(sy_, ey) + 8, min(sx_, mx) - 8:max(sx_, mx) + 8]
                        if ov.size:
                            cp = ov.copy()
                            cv2.line(frame, (sx_, sy_), (mx, my), BRAND[::-1], max(2, S(2)), cv2.LINE_AA)
                            cv2.circle(frame, (mx, my), S(6), BRAND[::-1], -1, cv2.LINE_AA)
                            cv2.addWeighted(ov, 0.78, cp, 0.22, 0, ov)
        return frame

    return render_frame


# ---------------------------------------------------------------------------
# template: hook_hero
# ---------------------------------------------------------------------------
def _fit_headline(ctx: _Ctx, lines: list[dict[str, Any]], max_w: int, max_size: int = 128, min_size: int = 72) -> int:
    for size in range(max_size, min_size - 1, -4):
        f = ctx.F(F_BLACK, size)
        tr = -0.02 * f.size
        if max(text_w(f, ln["text"], tr) for ln in lines) <= ctx.S(max_w):
            return size
    return min_size


def _perspective_window(ctx: _Ctx, shot: dict[str, Any], region: list[float], vw: int, vh: int):
    S = ctx.S
    chh = S(44)
    content, _, _, _ = warp_region(shot, region[0], region[1], region[2], vw, vh - chh)
    win = browser_frame_rgba(content, vw, vh, "taxcleanza.com", radius=S(18), chrome_h=chh, sf=ctx.sf * 0.8)
    pad = S(90)
    canvas = np.zeros((vh + 2 * pad, vw + 2 * pad, 4), np.uint8)
    sh = shadow_alpha((vw, vh), S(18), pad, S(26), 190, dy=S(30))
    canvas[..., 3] = (sh * 255).astype(np.uint8)
    im = Image.fromarray(canvas, "RGBA")
    im.alpha_composite(win, (pad, pad))
    im.alpha_composite(gradient_border((vw, vh), S(18), max(1, S(2)), 0.32, 0.06), (pad, pad))
    arr = np.array(im)
    src = np.float32([[pad, pad], [pad + vw, pad], [pad + vw, pad + vh], [pad, pad + vh]])
    dst = np.float32([[pad, pad], [pad + vw * 0.962, pad + vh * 0.035], [pad + vw * 0.962, pad + vh * 0.965], [pad, pad + vh]])
    M = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(arr, M, (arr.shape[1], arr.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    return pack_layer(Image.fromarray(warped, "RGBA"))[0], pad


def _build_hook_hero(ctx: _Ctx):
    S, w, h, fps = ctx.S, ctx.w, ctx.h, ctx.fps
    p = ctx.payload
    lines = p["headline_lines"]
    has_vis = bool(p.get("visual"))
    col_w = 940 if has_vis else 1500
    size = _fit_headline(ctx, lines, col_w, int(p.get("max_size", 128)))
    f_h = ctx.F(F_BLACK, size)
    tr = -0.02 * f_h.size
    lh = int(f_h.size * 1.05)
    # vertical rhythm
    sub_font = ctx.F(F_LIGHT, 36)
    sub_lines = balanced_wrap(p.get("subline", ""), sub_font, S(900 if has_vis else 1100)) if p.get("subline") else []
    sub_lh = int(sub_font.size * 1.45)
    block_h = S(62) + len(lines) * lh + (S(34) + len(sub_lines) * sub_lh if sub_lines else 0)
    y0 = int(max(S(130), S(470) - block_h / 2))
    x0 = S(120)
    kicker = _label_layer(ctx, p.get("kicker", ""), BRAND_HI, 22, dot=False, line=True) if p.get("kicker") else None
    # words
    words: list[dict[str, Any]] = []
    delays = [3, 2, 4, 3]
    cum = 0
    base_y = y0 + S(62)
    last_accent_line = None
    for li, ln in enumerate(lines):
        ws = ln["text"].split()
        widths = [text_w(f_h, wd, tr) for wd in ws]
        sp = f_h.getlength(" ") + tr
        line_w = sum(widths) + sp * (len(ws) - 1)
        x = 0.0
        accent = ln.get("accent", False)
        col = tuple(ln.get("color", TEXT))
        for wd, ww_ in zip(ws, widths):
            pad = S(12)
            if accent:
                im, base = text_image(wd, f_h, col, tr, pad=pad, grad=(BRAND_HI, INFO), grad_x=(pad - x, pad - x + line_w))
            else:
                im, base = text_image(wd, f_h, col, tr, pad=pad)
            lay = pack_layer(im)[0]
            words.append({"layer": lay, "x": x0 + x - pad, "y": base_y + li * lh + int(f_h.size * 0.86) - base, "t": 0.28 + cum / fps})
            cum += delays[len(words) % 4]
            x += ww_ + sp
        if accent:
            last_accent_line = (x0, base_y + li * lh + int(f_h.size * 0.86) + S(18), int(line_w))
    t_words_end = 0.28 + cum / fps + 0.3
    sub_layer = None
    if sub_lines:
        im = _blank(S(920 if has_vis else 1120), len(sub_lines) * sub_lh + S(20))
        d = ImageDraw.Draw(im)
        for k, ln_ in enumerate(sub_lines):
            d.text((S(4), (k + 1) * sub_lh - S(12)), ln_, font=sub_font, fill=TEXT_2 + (255,), anchor="ls")
        sub_layer = pack_layer(im)[0]
    sub_y = base_y + len(lines) * lh + S(34)
    underline = None
    if last_accent_line:
        bw_, bh_ = last_accent_line[2], max(4, S(6))
        row = np.zeros((bh_, bw_, 3), np.uint8)
        gx = np.linspace(0, 1, bw_, dtype=np.float32)[:, None]
        c0 = np.array(BRAND_HI[::-1], dtype=np.float32)
        c1 = np.array(INFO[::-1], dtype=np.float32)
        row[:] = (c0 + (c1 - c0) * gx).astype(np.uint8)[None, :, :]
        underline = row
    # chips
    chips = [_pill_outline(ctx, c["label"], c.get("tone", "ok"), 24) for c in p.get("chips", [])]
    # visual
    vis = None
    glow_blob = None
    if has_vis:
        v = p["visual"]
        vshot = _load_shot(v["screenshot"])
        vw, vh = S(780), S(560)
        vis, vpad = _perspective_window(ctx, vshot, v.get("region", [960, 540, 1200]), vw, vh)
        glow_blob = radial_glow_add(S(520), S(380), BRAND, 0.34)
    badge = None
    if p.get("badge"):
        bd = p["badge"]
        bw_, bh_ = S(400), S(176)
        card, bpad = elevated_card(bw_, bh_, S(26), sf=ctx.sf, top_accent=BRAND)
        d = ImageDraw.Draw(card)
        f_l = ctx.F(F_SEMI, 22)
        draw_tracked(d, bpad + S(30), bpad + S(48), bd["label"].upper(), f_l, TEXT_2, 0.12 * f_l.size)
        badge = {"card": pack_layer(card)[0], "pad": bpad, "bd": bd, "w": bw_, "h": bh_}
    label_layer = None

    def render_frame(idx: int) -> np.ndarray:
        t = idx / fps
        frame = backdrop_frame(w, h, t)
        if glow_blob is not None:
            gx = S(1440) - glow_blob.shape[1] // 2
            gy = S(450) - glow_blob.shape[0] // 2
            blit_add(frame, glow_blob, gx, gy, fade(t, 0.1, 0.8) * (0.8 + 0.2 * math.sin(2 * math.pi * t / 4.0)))
        if kicker is not None:
            pk = out_back((t - 0.0) / 0.33, 1.3)
            blit(frame, kicker, x0 - S(6), y0 + int(S(16) * (1 - pk)) - S(8), opacity=fade(t, 0.0, 0.33))
        for wdict in words:
            tw_ = wdict["t"]
            e = out_expo((t - tw_) / (12 / fps))
            if e <= 0.0:
                continue
            blit(frame, wdict["layer"], int(wdict["x"]), int(wdict["y"] + S(34) * (1 - e)), opacity=fade(t, tw_, 12 / fps))
        if underline is not None and t > t_words_end:
            e = out_expo((t - t_words_end) / (14 / fps))
            ux, uy, uw = last_accent_line
            n_ = max(1, int(uw * e))
            frame[uy:uy + underline.shape[0], ux:ux + n_] = underline[:, :n_]
        if sub_layer is not None:
            t_s = t_words_end - 0.05
            blit(frame, sub_layer, x0 - S(4), int(sub_y + S(14) * (1 - out_quart((t - t_s) / (14 / fps)))), opacity=fade(t, t_s, 14 / fps))
        if vis is not None:
            t_v = 0.2
            e = out_expo((t - t_v) / (22 / fps))
            fl = S(8) * math.sin(1.2 * t)
            vx = S(1050) - vpad + int(S(260) * (1 - e))
            vy = S(170) - vpad + int(fl)
            blit(frame, vis, vx, vy, opacity=fade(t, t_v, 22 / fps))
        if badge is not None:
            t_b = 0.9
            pb = out_back((t - t_b) / 0.5, 1.5)
            bd = badge["bd"]
            fl = S(5) * math.sin(1.2 * t + 1.0)
            bx = S(960) - badge["pad"]
            by = int(S(640) - badge["pad"] + fl + S(30) * (1 - pb))
            op = fade(t, t_b, 0.5)
            blit(frame, badge["card"], bx, by, opacity=op)
            if "count_to" in bd:
                v_ = int(round(bd["count_to"] * out_quart((t - t_b - 0.2) / 0.9)))
                txt = f"{bd.get('prefix', '')}{v_}{bd.get('suffix', '')}"
            else:
                txt = bd["text"]
            lay = _num_layer(ctx, txt, 72, F_MONO, BAD if bd.get("tone") == "alert" else BRAND_HI)
            pop = 1.0
            blit(frame, lay, bx + badge["pad"] + S(26), by + badge["pad"] + S(66), opacity=op * pop)
        if chips:
            cx = x0
            for ci, ch in enumerate(chips):
                t_c = t_words_end + 0.1 + sum([6, 5, 4, 4][:ci]) / fps
                pc = out_back((t - t_c) / (14 / fps), 1.3)
                fl = S(3) * math.sin(2 * math.pi * (t / 3.2 + ci * 0.2))
                blit(frame, ch, cx, int(S(836) + S(16) * (1 - pc) + fl), opacity=fade(t, t_c, 14 / fps))
                cx += ch["w"] + S(20)
        return frame

    return render_frame


# ---------------------------------------------------------------------------
# template: comparison_split
# ---------------------------------------------------------------------------
def _build_comparison(ctx: _Ctx):
    S, w, h, fps, dur = ctx.S, ctx.w, ctx.h, ctx.fps, ctx.dur
    p = ctx.payload
    f_title = ctx.F(F_BOLD, 64)
    title_l, tb, tp = _text_layer(p["title"], f_title, TEXT, -0.01 * f_title.size, pad=S(8))
    CW, CH_ = 780, 610
    cx_l, cx_r, cy_c = 120, 1020, 205

    def build_card(side: dict[str, Any], winner: bool):
        card, cpad = elevated_card(S(CW), S(CH_), S(28), sf=ctx.sf, top_accent=BRAND if winner else None)
        d = ImageDraw.Draw(card)
        f_tag, f_head, f_row = ctx.F(F_SEMI, 22), ctx.F(F_BOLD, 44), ctx.F(F_SEMI, 30)
        col = BRAND_HI if winner else BAD
        x = cpad + S(40)
        draw_tracked(d, x + S(24), cpad + S(66), side["tag"].upper(), f_tag, col, 0.12 * f_tag.size)
        r = S(5)
        d.ellipse([x, cpad + S(66) - S(11) - r, x + 2 * r, cpad + S(66) - S(11) + r], fill=tuple(col) + (255,))
        d.text((x, cpad + S(130)), side["heading"], font=f_head, fill=TEXT + (255,), anchor="ls")
        d.line([(x, cpad + S(158)), (cpad + S(CW) - S(40), cpad + S(158))], fill=(255, 255, 255, 30), width=max(1, S(1.5)))
        row_pos = []
        for i, item in enumerate(side["items"]):
            ry = cpad + S(184 + i * 86)
            d.text((x + S(68), ry + S(43)), item, font=f_row, fill=tuple(TEXT if winner else (200, 208, 222)) + (255,), anchor="lm")
            if i < len(side["items"]) - 1:
                d.line([(x, ry + S(86)), (cpad + S(CW) - S(40), ry + S(86))], fill=(255, 255, 255, 16), width=1)
            row_pos.append((ry, i))
        lay = pack_layer(card)[0]
        # row text layers are baked in; icons are drawn per frame (draw-on)
        icons = [(S(CW) // 1 and (S(40) + S(22)), S(184 + i * 86) + S(43) - S(0)) for i in range(len(side["items"]))]
        return lay, cpad, icons

    left = build_card(p["left"], False)
    right = build_card(p["right"], True)
    dimmer = pack_layer(rrect_gradient((S(CW), S(CH_)), S(28), (0, 0, 0), (0, 0, 0), 200))[0]
    glow_r = glow_add((S(CW), S(CH_)), BRAND, 0.7, S(46), S(110))
    vs_card, vs_pad = elevated_card(S(84), S(84), S(42), sf=ctx.sf)
    d = ImageDraw.Draw(vs_card)
    d.text((vs_pad + S(42), vs_pad + S(43)), "VS", font=ctx.F(F_BLACK, 30), fill=TEXT_2 + (255,), anchor="mm")
    vs_layer = pack_layer(vs_card)[0]
    hero = p["right"].get("hero")
    t_emph = max(2.0, 0.55 * dur)
    state = {}

    def render_frame(idx: int) -> np.ndarray:
        t = idx / fps
        frame = backdrop_frame(w, h, t)
        pt = out_expo(t / 0.4)
        blit(frame, title_l, (w - title_l["w"]) // 2, S(86) - S(12) + int(S(22) * (1 - pt)), opacity=fade(t, 0.0, 0.4))
        pl, pr = out_expo((t - 0.05) / 0.42), out_expo((t - 0.1) / 0.42)
        lx = S(cx_l) - left[1] - int(S(80) * (1 - pl))
        rx = S(cx_r) - right[1] + int(S(80) * (1 - pr))
        cyy = S(cy_c) - left[1]
        emph = in_out_quart((t - t_emph) / (14 / fps))
        pulse = 0.55 + 0.45 * math.sin(2 * math.pi * t / 1.6) if emph > 0 else 0.0
        if emph > 0:
            blit_add(frame, glow_r, S(cx_r) - S(110), S(cy_c) - S(110), 0.9 * emph * (0.65 + 0.35 * pulse))
        blit(frame, left[0], lx, cyy, opacity=fade(t, 0.05, 0.42) * (1 - 0.38 * emph))
        blit(frame, right[0], rx, cyy, opacity=fade(t, 0.1, 0.42))
        if emph > 0:
            blit(frame, dimmer, S(cx_l), S(cy_c), opacity=0.5 * emph)
        # animated icons (X on the left, check on the right), stagger 5f
        for side, base_x, lay, win_ in ((p["left"], S(cx_l), left, False), (p["right"], S(cx_r), right, True)):
            off_t = 0.05 if not win_ else 0.1
            for i in range(len(side["items"])):
                t_i = 0.45 + off_t + i * 0.18
                ip = out_expo((t - t_i) / 0.3)
                if ip <= 0:
                    continue
                cxp = base_x + S(40 + 22)
                cyp = S(cy_c) + S(184 + i * 86) + S(43)
                r_ = S(22)
                col = BRAND if win_ else (150, 60, 66)
                dim_k = (1 - 0.4 * emph) if not win_ else 1.0
                cv2.circle(frame, (cxp, cyp), int(r_ * out_back(ip, 1.6)), tuple(int(c * 0.22 * dim_k + 6) for c in col[::-1]), -1, cv2.LINE_AA)
                (cv_check if win_ else cv_x)(frame, cxp, cyp, S(30), out_expo((t - t_i - 0.08) / 0.3), BRAND_HI if win_ else BAD, max(2, S(4)))
        # VS badge
        pv = out_back((t - 0.55) / 0.4, 1.8)
        if pv > 0:
            vs_s = scaled_layer(vs_layer, clamp(pv, 0.05, 1.2)) if pv < 0.99 else vs_layer
            blit(frame, vs_s, S(960) - vs_s["w"] // 2, S(cy_c + CH_ / 2 - 10) - vs_s["h"] // 2, opacity=fade(t, 0.55, 0.4))
        # hero number on winner card
        if hero:
            t_h = 0.9
            op = fade(t, t_h, 0.5)
            val = hero.get("count_to")
            if val is not None:
                txt = f"{int(round(val * out_quart((t - t_h) / 0.8)))}{hero.get('suffix', '')}"
            else:
                txt = hero["text"]
            lay = _num_layer(ctx, txt, 76, F_BLACK, BRAND_HI)
            blit(frame, lay, S(cx_r + 40) - S(6), S(cy_c + CH_ - 108), opacity=op)
            lab = _num_layer(ctx, hero.get("label", ""), 26, F_SEMI, TEXT_2)
            blit(frame, lab, S(cx_r + 40) + lay["w"] + S(10), S(cy_c + CH_ - 70), opacity=op)
        return frame

    return render_frame


# ---------------------------------------------------------------------------
# template: workflow_bento
# ---------------------------------------------------------------------------
def _build_bento(ctx: _Ctx):
    S, w, h, fps, dur = ctx.S, ctx.w, ctx.h, ctx.fps, ctx.dur
    p = ctx.payload
    f_t = ctx.F(F_BOLD, 64)
    title_l = _text_layer(p["title"], f_t, TEXT, -0.01 * f_t.size, pad=S(8))[0]
    sub_l = _text_layer(p["subtitle"], ctx.F(F_REG, 30), TEXT_2, pad=S(6))[0] if p.get("subtitle") else None
    cards_spec = p["cards"]
    n = len(cards_spec)
    widths = [820, 380, 380] if n == 3 else [820, 820][:n]
    gap = 32
    total = sum(widths) + gap * (n - 1)
    x_start = (1920 - total) // 2
    CY, CHH = 324, 530
    cards = []
    xx = x_start
    for i, (cs, cw_) in enumerate(zip(cards_spec, widths)):
        card, cpad = elevated_card(S(cw_), S(CHH), S(28), sf=ctx.sf, top_accent=BRAND if i == n - 1 else None)
        d = ImageDraw.Draw(card)
        f_step, f_ct, f_cb = ctx.F(F_SEMI, 22), ctx.F(F_BOLD, 40), ctx.F(F_REG, 26)
        x = cpad + S(32)
        y = cpad + S(32)
        if cs.get("shot"):
            sh = cs["shot"]
            bw_, bh_ = S(cw_ - 64), S(300)
            content, _, _, _ = warp_region(_load_shot(sh["screenshot"]), sh["region"][0], sh["region"][1], sh["region"][2], bw_, bh_ - S(40))
            win = browser_frame_rgba(content, bw_, bh_, "taxcleanza.com", radius=S(14), chrome_h=S(40), sf=ctx.sf * 0.7)
            card.alpha_composite(win, (x, y))
            y += bh_ + S(26)
        draw_tracked(d, x, y + S(22), cs["step"], f_step, BRAND_HI, 0.12 * f_step.size)
        y += S(30)
        for ln in balanced_wrap(cs["title"], f_ct, S(cw_ - 64))[:3]:
            y += S(50)
            d.text((x, y), ln, font=f_ct, fill=TEXT + (255,), anchor="ls")
        y += S(12)
        for ln in wrap_lines(cs["body"], f_cb, S(cw_ - 64))[:4]:
            y += S(37)
            d.text((x, y), ln, font=f_cb, fill=TEXT_2 + (255,), anchor="ls")
        lay = pack_layer(card)[0]
        gl = glow_add((S(cw_), S(CHH)), BRAND, 0.8, S(30), S(80))
        cards.append({"layer": lay, "pad": cpad, "x": S(xx), "w": cw_, "glow": gl, "spec": cs})
        xx += cw_ + gap
    seg = max(0.9, (dur - 1.4) / max(1, n))
    dot_layer = None

    def render_frame(idx: int) -> np.ndarray:
        t = idx / fps
        frame = backdrop_frame(w, h, t)
        pt = out_expo(t / 0.4)
        blit(frame, title_l, S(120) - S(8), S(96) + int(S(18) * (1 - pt)), opacity=fade(t, 0, 0.4))
        if sub_l is not None:
            blit(frame, sub_l, S(120) - S(6), S(186) + int(S(14) * (1 - pt)), opacity=fade(t, 0.1, 0.4))
        # progress rail with nodes
        ry = S(290)
        rail_x0 = cards[0]["x"] + S(cards[0]["w"] // 2)
        rail_x1 = cards[-1]["x"] + S(cards[-1]["w"] // 2)
        re_ = out_expo((t - 0.2) / 0.7)
        xe = int(rail_x0 + (rail_x1 - rail_x0) * re_)
        for xd in range(rail_x0, xe, S(18)):
            cv2.line(frame, (xd, ry), (min(xd + S(9), xe), ry), BRAND[::-1], max(2, S(2)), cv2.LINE_AA)
        active = -1
        t_act0 = 1.0
        if t >= t_act0:
            active = min(n - 1, int((t - t_act0) / seg))
        for ci, c in enumerate(cards):
            nx = c["x"] + S(c["w"] // 2)
            if t > 0.2 + 0.7 * (ci / max(1, n - 1)):
                cv2.circle(frame, (nx, ry), S(10), BRAND_HI[::-1] if ci <= active else (90, 70, 40), -1, cv2.LINE_AA)
                cv2.circle(frame, (nx, ry), S(10), (255, 255, 255), max(1, S(2)), cv2.LINE_AA)
        if active >= 0:
            a0 = max(0, active - 1)
            pos_a = cards[a0]["x"] + S(cards[a0]["w"] // 2)
            pos_b = cards[active]["x"] + S(cards[active]["w"] // 2)
            tt = clamp((t - t_act0 - active * seg) / 0.5)
            dx = int(pos_a + (pos_b - pos_a) * out_expo(tt)) if active > 0 else pos_b
            cv2.circle(frame, (dx, ry), S(7), (255, 255, 255), -1, cv2.LINE_AA)
        # cards: stagger 6/5/4f
        for ci, c in enumerate(cards):
            t_c = 0.1 + sum([6, 5, 4, 4][:ci]) / fps
            e = out_expo((t - t_c) / (16 / fps))
            lift = 0.0
            if ci == active:
                lift = S(8) * out_expo((t - t_act0 - ci * seg) / (10 / fps))
            fl = S(3) * math.sin(2 * math.pi * (t / 3.2 + ci * 0.2)) if t > t_c + 0.4 else 0
            y = int(S(CY) - c["pad"] + S(40) * (1 - e) - lift + fl)
            if ci == active:
                blit_add(frame, c["glow"], c["x"] - S(80), y + c["pad"] - S(80), out_expo((t - t_act0 - ci * seg) / 0.3) * (0.7 + 0.3 * math.sin(2 * math.pi * t / 1.4)))
            blit(frame, c["layer"], c["x"] - c["pad"], y, opacity=fade(t, t_c, 16 / fps))
            m = c["spec"].get("metric")
            if m is not None and e > 0.3:
                if isinstance(m, dict) and "count_to" in m:
                    v_ = int(round(m["count_to"] * out_quart((t - t_c - 0.3) / 0.9)))
                    txt = f"{m.get('prefix', '')}{v_}{m.get('suffix', '')}"
                else:
                    txt = m if isinstance(m, str) else m["text"]
                lay = _num_layer(ctx, txt, 56, F_MONO, BRAND_HI)
                blit(frame, lay, c["x"] + S(32) - S(4), y + c["pad"] + S(CHH) - S(104) , opacity=fade(t, t_c + 0.2, 0.4))
        return frame

    return render_frame


# ---------------------------------------------------------------------------
# template: cta_endcard
# ---------------------------------------------------------------------------
def _build_cta(ctx: _Ctx):
    S, w, h, fps, dur = ctx.S, ctx.w, ctx.h, ctx.fps, ctx.dur
    p = ctx.payload
    logo = _logo_layer(S(220))
    logo_glow = radial_glow_add(S(300), S(300), BRAND, 0.55)
    f_h = ctx.F(F_BLACK, 96)
    for sz_ in range(96, 63, -4):  # keep the headline on one line when it fits
        f_try = ctx.F(F_BLACK, sz_)
        if text_w(f_try, p.get("headline", ""), -0.02 * f_try.size) <= S(1560):
            f_h = f_try
            break
    tr = -0.02 * f_h.size
    head_lines = balanced_wrap(p.get("headline", "Try it free in your browser."), f_h, S(1560), tr)
    lh = int(f_h.size * 1.05)
    words = []
    cum = 0
    delays = [3, 2, 4, 3]
    for li, ln in enumerate(head_lines):
        ws = ln.split()
        widths = [text_w(f_h, wd, tr) for wd in ws]
        sp = f_h.getlength(" ") + tr
        line_w = sum(widths) + sp * (len(ws) - 1)
        x = (w - line_w) / 2
        for wd, ww_ in zip(ws, widths):
            pad = S(12)
            im, base = text_image(wd, f_h, TEXT, tr, pad=pad)
            words.append({"layer": pack_layer(im)[0], "x": x - pad, "y": S(338) + li * lh + int(f_h.size * 0.86) - base, "t": 0.35 + cum / fps})
            cum += delays[len(words) % 4]
            x += ww_ + sp
    t_end_words = 0.35 + cum / fps + 0.3
    sub_f = ctx.F(F_REG, 34)
    sub_l = _text_layer(p.get("subline", ""), sub_f, TEXT_2, pad=S(6))[0] if p.get("subline") else None
    sub_y = S(338) + len(head_lines) * lh + S(20)
    BW, BH = S(640), S(112)
    btn_im = _blank(BW + S(160), BH + S(160))
    bpad = S(80)
    g = rrect_gradient((BW, BH), BH // 2, BRAND, BRAND_DK, 255)
    btn_im.alpha_composite(g, (bpad, bpad))
    ImageDraw.Draw(btn_im).text((bpad + BW / 2, bpad + BH / 2 + S(2)), p.get("button", "Try it free"), font=ctx.F(F_BOLD, 38), fill=(4, 17, 12, 255), anchor="mm")
    btn_layer = pack_layer(btn_im)[0]
    btn_glow = glow_add((BW, BH), BRAND, 0.9, S(36), bpad)
    shine_w = S(150)
    strip = np.zeros((BH, BW + 2 * shine_w, 3), np.float32)
    xs = np.arange(BW + 2 * shine_w, dtype=np.float32)
    shine_mask_btn = np.array(_rr_mask((BW, BH), BH // 2), dtype=np.float32)[:, :, None] / 255.0
    url_f = ctx.F(F_SEMI, 44)
    url_l = _text_layer(p.get("url", "taxcleanza.com"), url_f, INFO, pad=S(8))[0]
    cursor_l, (chx, chy) = cursor_layer(S(60))
    cur_tx, cur_ty = S(960) + S(150), S(641) + S(24)
    t_click = min(1.9, max(1.2, dur - 1.0))
    bx, by = (w - BW) // 2, S(585)
    base_scale = {}

    def render_frame(idx: int) -> np.ndarray:
        t = idx / fps
        frame = backdrop_frame(w, h, t)
        blit_add(frame, logo_glow, w // 2 - logo_glow.shape[1] // 2, S(190) - logo_glow.shape[0] // 2, fade(t, 0.0, 0.6) * (0.75 + 0.25 * math.sin(2 * math.pi * t / 3.0)))
        pl = spring(t / 0.7)
        blit(frame, logo, (w - logo["w"]) // 2, int(S(80) + S(40) * (1 - pl)), opacity=fade(t, 0, 0.5))
        for wd in words:
            e = out_expo((t - wd["t"]) / (12 / fps))
            if e > 0:
                blit(frame, wd["layer"], int(wd["x"]), int(wd["y"] + S(34) * (1 - e)), opacity=fade(t, wd["t"], 12 / fps))
        if sub_l is not None:
            blit(frame, sub_l, (w - sub_l["w"]) // 2, int(sub_y + S(14) * (1 - out_quart((t - t_end_words) / 0.45))), opacity=fade(t, t_end_words, 0.45))
        t_b = t_end_words + 0.1
        eb = out_expo((t - t_b) / 0.5)
        if eb > 0:
            # pulse every 45f: scale 1 -> 1.04 and glow ring
            ph = (t - t_b) * fps % 45
            pulse = math.sin(math.pi * clamp(ph / 45.0)) if t > t_b + 0.6 else 0.0
            clicked = t > t_click
            sc = 1.0 + 0.04 * pulse - (0.03 * (1 - clamp((t - t_click) / 0.12)) if 0 <= t - t_click < 0.12 else 0)
            blit_add(frame, btn_glow, bx - bpad, by - bpad + int(S(30) * (1 - eb)), eb * (0.65 + 0.35 * pulse))
            lay = btn_layer if abs(sc - 1.0) < 0.004 else scaled_layer(btn_layer, sc)
            blit(frame, lay, bx - bpad - (lay["w"] - btn_layer["w"]) // 2, by - bpad - (lay["h"] - btn_layer["h"]) // 2 + int(S(30) * (1 - eb)), opacity=fade(t, t_b, 0.5))
            # shine sweep
            sp_ = ((t - t_b - 0.5) % 2.2) / 0.9
            if 0 <= sp_ <= 1 and t > t_b + 0.5:
                sx_ = int(-shine_w + (BW + shine_w) * sp_)
                band_ = np.clip(1 - np.abs((xs[: BW] - (sx_ + shine_w // 2)) / (shine_w / 2)), 0, 1)[None, :, None] * 150
                add_ = (band_ * shine_mask_btn).astype(np.uint8)
                add_ = np.repeat(add_, 3, axis=2)
                blit_add(frame, add_, bx, by + int(S(30) * (1 - eb)), 1.0)
            if pulse > 0.02:
                rr = int(S(6) + S(26) * pulse)
                cv_rrect_outline(frame, bx - rr, by - rr, bx + BW + rr, by + BH + rr, BH // 2 + rr, BRAND_HI, max(2, S(3))) if pulse < 0.98 else None
        t_u = t_b + 0.35
        if t > t_u:
            e = out_expo((t - t_u) / 0.5)
            uy = S(724)
            blit(frame, url_l, (w - url_l["w"]) // 2, uy, opacity=fade(t, t_u, 0.5))
            n_ = int(url_l["w"] * out_expo((t - t_u - 0.2) / 0.5))
            if n_ > 2:
                ux = (w - url_l["w"]) // 2 + S(8)
                frame[uy + url_l["h"] - S(6): uy + url_l["h"] - S(6) + max(2, S(3)), ux:ux + n_] = np.array(INFO[::-1], np.uint8)
        # cursor glides in and clicks
        if t > t_click - 1.1:
            q = in_out_quart((t - (t_click - 1.1)) / 0.9)
            sx0, sy0 = S(1230), S(480)
            from_ = (sx0, sy0)
            cxp = from_[0] + (cur_tx - from_[0]) * q
            cyp = from_[1] + (cur_ty - from_[1]) * q - S(40) * math.sin(math.pi * q) * (1 - q)
            dtc = t - t_click
            if 0 <= dtc <= 0.7:
                for dly, rmax in ((0.0, 52), (0.1, 82)):
                    qq = (dtc - dly) / 0.6
                    if 0 <= qq <= 1:
                        rr_ = S(8 + (rmax - 8) * out_expo(qq))
                        pm = rr_ + 8
                        x0_, y0_, x1_, y1_ = max(0, int(cur_tx) - pm), max(0, int(cur_ty) - pm), min(w, int(cur_tx) + pm), min(h, int(cur_ty) + pm)
                        roi = frame[y0_:y1_, x0_:x1_]
                        ov = roi.copy()
                        cv2.circle(ov, (int(cur_tx) - x0_, int(cur_ty) - y0_), rr_, (255, 255, 255), max(2, S(4)), cv2.LINE_AA)
                        cv2.addWeighted(ov, 0.8 * (1 - qq), roi, 1 - 0.8 * (1 - qq), 0, roi)
            blit(frame, cursor_l, int(cxp) - chx, int(cyp) - chy, opacity=out_quart((t - (t_click - 1.1)) / 0.2))
        return frame

    def post(frame: np.ndarray, idx: int) -> np.ndarray:  # slow 1.00 -> 1.03 push
        t = idx / fps
        s = 1.0 + 0.03 * smoothstep5(t / max(1.0, dur))
        M = np.float32([[s, 0, w / 2 * (1 - s)], [0, s, h / 2 * (1 - s)]])
        return cv2.warpAffine(frame, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    return render_frame, post


# ---------------------------------------------------------------------------
# public: scene generator
# ---------------------------------------------------------------------------
def build_scene_frame_generator(
    scene: dict[str, Any],
    w: int,
    h: int,
    fps: int,
    duration_s: float,
    cues: list[dict[str, Any]],
    video_progress_start: float,
    video_progress_end: float,
    prev_last: np.ndarray | None = None,
) -> tuple[int, Callable[[int], np.ndarray]]:
    ctx = _Ctx(scene, w, h, fps, duration_s, cues, video_progress_start, video_progress_end, prev_last)
    S = ctx.S
    template = scene["template"]
    post = None
    if template == "hook_hero":
        render_frame = _build_hook_hero(ctx)
    elif template == "ui_spotlight":
        render_frame = _build_ui_spotlight(ctx)
    elif template == "comparison_split":
        render_frame = _build_comparison(ctx)
    elif template == "workflow_bento":
        render_frame = _build_bento(ctx)
    elif template == "cta_endcard":
        render_frame, post = _build_cta(ctx)
    else:
        raise ValueError(f"Unknown template: {template}")

    # --- overlays: chrome, captions, progress -------------------------------
    logo_sm = _logo_layer(S(52))
    f_chap = ctx.F(F_SEMI, 22)
    chap_text = scene.get("chapter_pill", "TAXCLEAN").upper()
    chap_layer = None
    asc, desc = f_chap.getmetrics()
    chap_im = _blank(int(text_w(f_chap, chap_text, 0.12 * f_chap.size)) + S(12), asc + desc + S(10))
    draw_tracked(ImageDraw.Draw(chap_im), S(6), S(5) + asc, chap_text, f_chap, TEXT_2, 0.12 * f_chap.size)
    chap_layer = pack_layer(chap_im)[0]
    cue_list = _merge_cues(cues)
    hl_words = {x.lower() for x in scene.get("hl_words", [])}
    max_cap = 960 if scene["template"] == "cta_endcard" else 1680
    caps = [(c["start"], c["end"], _caption_layer(ctx, c["text"], hl_words, max_cap)) for c in cue_list]
    prog_h = max(2, S(3))
    prog_grad = np.zeros((prog_h, w, 3), np.uint8)
    gx = np.linspace(0, 1, w, dtype=np.float32)[:, None]
    prog_grad[:] = (np.array(BRAND_HI[::-1], np.float32) * (1 - gx) + np.array(BRAND[::-1], np.float32) * gx).astype(np.uint8)[None, :, :]
    transition = scene.get("transition_in") if prev_last is not None else None
    n_frames = ctx.n_frames

    def final_frame(idx: int) -> np.ndarray:
        t = idx / fps
        frame = render_frame(idx)
        if post is not None:
            frame = post(frame, idx)
        # chrome (logo + chapter pill with pulsing dot)
        op = fade(t, 0.0, 0.4)
        blit(frame, logo_sm, S(90), S(34), opacity=op)
        dot_x, dot_y = S(90) + S(52) + S(26), S(34) + S(26)
        pulse = 1.0 + 0.25 * (0.5 + 0.5 * math.sin(2 * math.pi * t))
        if op > 0.05:
            cv2.circle(frame, (dot_x, dot_y), int(S(6) * pulse), BRAND_HI[::-1], -1, cv2.LINE_AA)
        blit(frame, chap_layer, dot_x + S(16), dot_y - chap_layer["h"] // 2 + int(S(10) * (1 - out_back(t / 0.33, 1.3))), opacity=op)
        # frosted lower-third caption
        for cs_, ce_, cap in caps:
            if cs_ - 0.02 <= t <= ce_:
                e = out_expo((t - cs_) / 0.18)
                x = (w - cap["bw"]) // 2 - cap["pad"]
                yb = S(984) - cap["bh"]
                y = yb - cap["pad"] + int(S(12) * (1 - e))
                _frost(frame, cap, x + cap["pad"], y + cap["pad"], min(1.0, e))
                blit(frame, cap["layer"], x, y, opacity=min(1.0, e))
                break
        # progress bar
        pg = video_progress_start + (video_progress_end - video_progress_start) * (idx / max(1, n_frames - 1))
        bar_w = max(1, int(w * clamp(pg)))
        frame[h - prog_h:h] = (frame[h - prog_h:h].astype(np.uint16) * 100 >> 8).astype(np.uint8)
        frame[h - prog_h:h, :bar_w] = prog_grad[:, :bar_w]
        cv2.circle(frame, (bar_w, h - prog_h // 2 - 1), S(6), BRAND_HI[::-1], -1, cv2.LINE_AA)
        if transition and idx < TRANSITION_FRAMES.get(transition, 0):
            frame = apply_transition(transition, idx, frame, prev_last, ctx.sf)
        return frame

    final_frame.meta = ctx.meta  # type: ignore[attr-defined]
    return n_frames, final_frame


# ---------------------------------------------------------------------------
# thumbnails (1280x720)
# ---------------------------------------------------------------------------
def _draw_doc_icon(d: ImageDraw.ImageDraw, x: int, y: int, w_: int, h_: int, color: tuple, label: str, messy: bool = False):
    fold = w_ * 0.28
    d.polygon([(x, y), (x + w_ - fold, y), (x + w_, y + fold), (x + w_, y + h_), (x, y + h_)], fill=(250, 250, 252, 255), outline=(20, 24, 36, 255))
    d.polygon([(x + w_ - fold, y), (x + w_, y + fold), (x + w_ - fold, y + fold)], fill=(210, 214, 224, 255))
    d.rectangle([x, y + h_ * 0.42, x + w_, y + h_ * 0.72], fill=tuple(color) + (255,))
    d.text((x + w_ / 2, y + h_ * 0.57), label, font=font(F_BLACK, int(h_ * 0.2)), fill=(255, 255, 255, 255), anchor="mm")
    if messy:
        for i in range(3):
            d.line([(x + w_ * 0.15, y + h_ * (0.12 + i * 0.08)), (x + w_ * (0.55 + 0.1 * (i % 2)), y + h_ * (0.12 + i * 0.08))], fill=(120, 126, 140, 255), width=3)
        for i in range(2):
            d.line([(x + w_ * 0.15, y + h_ * (0.8 + i * 0.07)), (x + w_ * 0.8, y + h_ * (0.8 + i * 0.07))], fill=(120, 126, 140, 255), width=3)


def _paste(dst: Image.Image, src: Image.Image, x: int, y: int) -> None:
    """alpha-composite src onto dst at (x, y), tolerating negative / overflowing offsets."""
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(dst.width, x + src.width), min(dst.height, y + src.height)
    if x1 <= x0 or y1 <= y0:
        return
    dst.alpha_composite(src.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


def generate_youtube_thumbnail(out_path: Path, spec: dict[str, Any]) -> Path:
    """1280x720 thumbnail: 3-word Black headline, zoomed tilted browser crop, callout circle/arrow.

    spec: lines [(text, rgb)], sticker, screenshot, region [cx,cy,w] (css px), circle [cx,cy,rx,ry] (css px),
    arrow [x0,y0,x1,y1] (thumbnail px), ba (before/after icons), tilt (deg)."""
    W, H = 1280, 720
    bg = np.zeros((H, W, 3), np.float32)
    bg[:] = np.array(BG0, np.float32)
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    gx, gy = spec.get("glow_at", (920, 380))
    gl = np.exp(-(((X - gx) / 520) ** 2 + ((Y - gy) / 400) ** 2)) * 0.40
    bg += gl[:, :, None] * (np.array(BRAND, np.float32) - bg)
    gl2 = np.exp(-(((X - 120) / 380) ** 2 + ((Y - 700) / 260) ** 2)) * 0.16
    bg += gl2[:, :, None] * (np.array((37, 99, 235), np.float32) - bg)
    bg += np.random.default_rng(3).normal(0, 1.6, (H, W, 1)).astype(np.float32)
    im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # --- UI card: browser frame around a zoomed crop, tilted, glowing ---
    shot = _load_shot(spec["screenshot"])
    cx, cy, wd = spec["region"]
    cw_, ch_, chrome = 640, 520, 44
    content, s_, left, top = warp_region(shot, cx, cy, wd, cw_, ch_ - chrome)
    win = browser_frame_rgba(content, cw_, ch_, "taxcleanza.com", radius=20, chrome_h=chrome, sf=0.8)
    if spec.get("circle"):
        ccx, ccy, rx, ry = spec["circle"]
        px, py = (ccx - left) * s_, (ccy - top) * s_ + chrome
        ImageDraw.Draw(win).ellipse([px - rx * s_, py - ry * s_, px + rx * s_, py + ry * s_], outline=WARN + (255,), width=9)
    pad = 120
    arr = np.zeros((ch_ + 2 * pad, cw_ + 2 * pad, 4), np.uint8)
    arr[..., 3] = (shadow_alpha((cw_, ch_), 20, pad, 26, 200, dy=24) * 255).astype(np.uint8)
    card = Image.fromarray(arr, "RGBA")
    card.alpha_composite(win, (pad, pad))
    card.alpha_composite(gradient_border((cw_, ch_), 20, 3, 0.55, 0.15), (pad, pad))
    glow = glow_add((cw_, ch_), BRAND, 0.9, 38, pad)
    M = cv2.getRotationMatrix2D((card.width / 2, card.height / 2), float(spec.get("tilt", 4)), 1.0)
    card_arr = cv2.warpAffine(np.array(card), M, card.size, flags=cv2.INTER_CUBIC, borderValue=(0, 0, 0, 0))
    glow_r = cv2.warpAffine(glow, M, card.size, flags=cv2.INTER_LINEAR)
    ox, oy = 600 - pad, 100 - pad
    base = np.array(im.convert("RGB"))[:, :, ::-1].copy()
    blit_add(base, glow_r, ox, oy, 1.0)
    im = Image.fromarray(base[:, :, ::-1], "RGB").convert("RGBA")
    _paste(im, Image.fromarray(card_arr, "RGBA"), ox, oy)

    # --- before / after strip (messy PDF -> clean Excel) ---
    if spec.get("ba"):
        d = ImageDraw.Draw(im)
        bx, by = 880, 612
        _draw_doc_icon(d, bx, by, 60, 82, (220, 38, 38), "PDF", messy=True)
        d.line([(bx + 80, by + 42), (bx + 138, by + 42)], fill=WARN + (255,), width=10)
        d.polygon([(bx + 130, by + 24), (bx + 160, by + 42), (bx + 130, by + 60)], fill=WARN + (255,))
        _draw_doc_icon(d, bx + 180, by, 60, 82, (22, 163, 74), "XLS")

    # --- headline: Segoe UI Black, tracking -3%, black stroke + soft shadow ---
    lines = spec["lines"]
    size, maxw = 190, spec.get("max_w", 525)
    while size > 110:
        f = font(F_BLACK, size)
        if max(text_w(f, t_, -0.03 * size) for t_, _ in lines) <= maxw:
            break
        size -= 6
    f = font(F_BLACK, size)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    base_y = 90 + int(0.80 * size)
    for i, (txt, col) in enumerate(lines):
        t_im, bl = text_image(txt, f, col, -0.03 * size, pad=16, stroke=8, stroke_fill=(0, 0, 0))
        _paste(lay, t_im, 56 - 24, base_y + int(i * 0.92 * size) - bl)
    sa = np.array(lay.filter(ImageFilter.GaussianBlur(14)))
    sa[..., :3] = 0
    sa[..., 3] = np.clip(sa[..., 3].astype(np.int32) * 1.5, 0, 255).astype(np.uint8)
    _paste(im, Image.fromarray(sa, "RGBA"), 0, 8)
    im.alpha_composite(lay)

    # --- hand-drawn style arrow ---
    if spec.get("arrow"):
        x0, y0, x1, y1 = spec["arrow"]
        ar = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ad = ImageDraw.Draw(ar)
        mx, my = (x0 + x1) / 2 + (y1 - y0) * 0.22, (y0 + y1) / 2 - (x1 - x0) * 0.22
        curve = []
        for k in range(31):
            u = k / 30
            curve.append(((1 - u) ** 2 * x0 + 2 * (1 - u) * u * mx + u * u * x1, (1 - u) ** 2 * y0 + 2 * (1 - u) * u * my + u * u * y1))
        ad.line(curve, fill=(0, 0, 0, 255), width=20, joint="curve")
        ad.line(curve, fill=WARN + (255,), width=11, joint="curve")
        a_ = math.atan2(curve[-1][1] - curve[-5][1], curve[-1][0] - curve[-5][0])
        hp = [(x1 + math.cos(a_) * 10, y1 + math.sin(a_) * 10)]
        for da in (2.5, -2.5):
            hp.append((x1 + math.cos(a_ + da) * 46, y1 + math.sin(a_ + da) * 46))
        ad.polygon(hp, fill=(0, 0, 0, 255), outline=(0, 0, 0, 255), width=10)
        ad.polygon(hp, fill=WARN + (255,))
        im.alpha_composite(ar)

    # --- sticker (rotated) ---
    if spec.get("sticker"):
        f_s = font(F_BLACK, 58)
        tw = int(f_s.getlength(spec["sticker"]))
        st = Image.new("RGBA", (tw + 90, 120), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sd.rounded_rectangle([8, 12, tw + 76, 106], radius=18, fill=(0, 0, 0, 130))
        sd.rounded_rectangle([0, 4, tw + 68, 98], radius=18, fill=WARN + (255,))
        sd.text(((tw + 68) / 2, 52), spec["sticker"], font=f_s, fill=(10, 14, 24, 255), anchor="mm")
        st = st.rotate(4, expand=True, resample=Image.Resampling.BICUBIC)
        pos = spec.get("sticker_pos") or (52, int(min(604, base_y + (len(lines) - 1) * 0.92 * size + 0.2 * size + 14)))
        _paste(im, st, pos[0], pos[1])

    # --- site TC. brand mark ---
    lg = _site_logo_pil(72)
    _paste(im, lg, W - 72 - 28, 22)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(str(out_path), quality=95)
    return out_path
