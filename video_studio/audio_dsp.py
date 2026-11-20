"""NumPy DSP helpers, SFX synthesis and the continuous 96 BPM music track.

No SciPy: static filters are zero-phase FFT filters, loudness measuring uses ffmpeg ebur128.
"""

from __future__ import annotations

import math
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 48000
BPM = 96.0
BEAT_S = 60.0 / BPM            # 0.625 s
BAR_S = BEAT_S * 4.0           # 2.5 s
LOOP_BARS = 32                 # 4 x the 8-bar chord loop
MUSIC_LOOP_S = LOOP_BARS * BAR_S   # 80 s, seamless loop
MUSIC_TARGET_LUFS = -20.0      # unducked integrated loudness of the stored track

# Nominal absolute SFX peaks (VO peak after chain ~ 0.5 FS), per Sound Director table
VO_REF_PEAK = 0.5


def _db(x: float) -> float:
    return 10 ** (x / 20.0)


# --------------------------------------------------------------------------- IO
def write_wav(path: Path, samples: np.ndarray, sr: int = SAMPLE_RATE) -> None:
    clipped = np.clip(samples, -0.999, 0.999)
    pcm = (clipped * 32767.0).astype(np.int16)
    ch = 1 if pcm.ndim == 1 else pcm.shape[1]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def read_wav_stereo(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
    if ch == 1:
        return np.column_stack([arr, arr])
    return arr.reshape(-1, ch)[:, :2].copy()


# ------------------------------------------------------------------ measuring
_RE_I = re.compile(r"^\s*I:\s*(-?[\d.]+|-inf)\s+LUFS", re.M)
_RE_TP = re.compile(r"Peak:\s*(-?[\d.]+|-inf)\s+dBFS", re.M)
_RE_LRA = re.compile(r"^\s*LRA:\s*(-?[\d.]+)\s+LU", re.M)


def measure_loudness(path: Path | str) -> dict[str, float]:
    """Integrated LUFS, true peak dBTP and LRA of any audio/video file via ffmpeg ebur128."""
    res = subprocess.run(
        ["ffmpeg", "-nostats", "-hide_banner", "-i", str(path), "-vn",
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    txt = res.stderr
    summ = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt

    def _f(rx, s, default=-70.0):
        m = rx.findall(s)
        if not m:
            return default
        v = m[-1]
        return -120.0 if v == "-inf" else float(v)

    return {"lufs": _f(_RE_I, summ), "true_peak": _f(_RE_TP, summ), "lra": _f(_RE_LRA, summ, 0.0)}


def ffmpeg_filter_wav(src: Path, dst: Path, af: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af,
                    "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a", "pcm_s16le", str(dst)], check=True)


# -------------------------------------------------------------------- filters
def fft_filter(x: np.ndarray, hp: float | None = None, lp: float | None = None,
               sr: int = SAMPLE_RATE, order: float = 2.0) -> np.ndarray:
    """Zero-phase smooth high/low-pass (Butterworth-shaped magnitude) along axis 0."""
    n = x.shape[0]
    spec = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    g = np.ones_like(f)
    if hp:
        g *= 1.0 / np.sqrt(1.0 + (hp / np.maximum(f, 1e-3)) ** (2 * order))
    if lp:
        g *= 1.0 / np.sqrt(1.0 + (f / lp) ** (2 * order))
    if x.ndim == 2:
        g = g[:, None]
    return np.fft.irfft(spec * g, n=n, axis=0).astype(np.float32)


def _band_noise(n: int, f_lo: float, f_hi: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return fft_filter(rng.normal(0, 1, n).astype(np.float32), hp=f_lo, lp=f_hi, order=3.0)


def _pink(n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    spec = np.fft.rfft(rng.normal(0, 1, n))
    f = np.fft.rfftfreq(n, 1.0 / SAMPLE_RATE)
    spec /= np.sqrt(np.maximum(f, 20.0))
    out = np.fft.irfft(spec, n=n)
    return (out / (np.max(np.abs(out)) + 1e-9)).astype(np.float32)


def _sweep_bands(n: int, seed: int, cutoff_t: np.ndarray, f_min: float, f_max: float,
                 mode: str, nbands: int = 14) -> np.ndarray:
    """Time-varying filtered noise. mode='band': bandpass tracking cutoff_t (Hz per sample);
    mode='hp': highpass whose cutoff follows cutoff_t."""
    centers = np.geomspace(f_min, f_max, nbands)
    lc = np.log(cutoff_t)
    out = np.zeros(n, dtype=np.float32)
    step = math.log(f_max / f_min) / (nbands - 1)
    for i, fc in enumerate(centers):
        lo, hi = fc / 2 ** (0.5 * step / math.log(2)), fc * 2 ** (0.5 * step / math.log(2))
        band = _band_noise(n, lo, hi, seed + i)
        d = (lc - math.log(fc)) / step
        if mode == "band":
            gain = np.exp(-0.5 * (d / 0.9) ** 2)
        else:
            gain = 1.0 / (1.0 + np.exp(d * 3.0))   # passes bands above cutoff
        out += band * gain.astype(np.float32)
    return out


def reverb_tail(x: np.ndarray, t60: float = 0.3, wet: float = 0.25, seed: int = 7) -> np.ndarray:
    """Short noise-IR reverb tail appended (output longer than input by t60)."""
    n_ir = int(t60 * SAMPLE_RATE)
    rng = np.random.default_rng(seed)
    ir = rng.normal(0, 1, (n_ir, 2)) * np.exp(-6.9 * np.arange(n_ir) / n_ir)[:, None]
    ir = fft_filter(ir.astype(np.float32), hp=300, lp=7000)
    ir /= np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True)) + 1e-9
    out_n = x.shape[0] + n_ir
    wetsig = np.zeros((out_n, 2), dtype=np.float32)
    nfft = 1 << (out_n - 1).bit_length()
    for c in range(2):
        xs = x[:, c] if x.ndim == 2 else x
        w = np.fft.irfft(np.fft.rfft(xs, nfft) * np.fft.rfft(ir[:, c], nfft), nfft)[:out_n]
        wetsig[:, c] = w
    dry = np.zeros((out_n, 2), dtype=np.float32)
    dry[: x.shape[0]] = x if x.ndim == 2 else np.column_stack([x, x])
    return dry + wetsig * wet


def _norm_peak(x: np.ndarray, peak: float) -> np.ndarray:
    return (x * (peak / (np.max(np.abs(x)) + 1e-9))).astype(np.float32)


def _fade_edges(x: np.ndarray, ms: float = 4.0) -> np.ndarray:
    k = int(ms / 1000 * SAMPLE_RATE)
    if k > 1 and len(x) > 2 * k:
        r = np.linspace(0, 1, k)[:, None] if x.ndim == 2 else np.linspace(0, 1, k)
        x[:k] *= r
        x[-k:] *= r[::-1]
    return x


# ------------------------------------------------------------------------ SFX
def _t(dur: float) -> np.ndarray:
    return np.arange(int(SAMPLE_RATE * dur)) / SAMPLE_RATE


def make_tick() -> np.ndarray:
    t = _t(0.035)
    sig = np.sin(2 * math.pi * 1650 * t) * np.exp(-t * 90.0) * np.minimum(1.0, t * 1500)
    sig = fft_filter(sig.astype(np.float32), hp=150)
    sig = _norm_peak(sig, VO_REF_PEAK * _db(-24))
    return np.column_stack([sig, sig])


def make_pop() -> np.ndarray:
    dur = 0.08
    t = _t(dur)
    freq = 520 + 480 * (t / dur)
    ph = 2 * math.pi * np.cumsum(freq) / SAMPLE_RATE
    env = np.sin(math.pi * np.minimum(t / dur, 1.0)) ** 0.6 * np.exp(-t * 18.0)
    sig = fft_filter((np.sin(ph) * env).astype(np.float32), hp=150)
    sig = _norm_peak(sig, VO_REF_PEAK * _db(-22))
    return np.column_stack([sig, sig])


def _bell(freqs: list[float], dur: float, decay: float, stagger: float, amps: list[float] | None = None) -> np.ndarray:
    t = _t(dur)
    sig = np.zeros_like(t)
    amps = amps or [1.0] * len(freqs)
    for i, (f, a) in enumerate(zip(freqs, amps)):
        lt = np.maximum(0.0, t - i * stagger)
        env = np.where(t >= i * stagger, (1 - np.exp(-lt * 400)) * np.exp(-lt * decay), 0.0)
        sig += a * env * (np.sin(2 * math.pi * f * lt) + 0.18 * np.sin(2 * math.pi * f * 2.76 * lt) * np.exp(-lt * decay * 1.6))
    return sig.astype(np.float32)


def make_chime() -> np.ndarray:
    # Cmaj9 bell: E5, G5, B5, D6; ~0.7 s decay
    s = _bell([659.25, 783.99, 987.77, 1174.66], 0.9, 6.5, 0.03, [1.0, 0.85, 0.7, 0.55])
    s = fft_filter(s, hp=150)
    s = _norm_peak(s, VO_REF_PEAK * _db(-20))
    st = np.column_stack([s, np.roll(s, 40)])  # tiny Haas widening
    return _fade_edges(st, 6)


def make_bell() -> np.ndarray:
    """Final CTA bell: E6 1318 Hz, 1.4 s decay."""
    s = _bell([1318.51, 659.25 * 1.0], 2.2, 3.3, 0.0, [1.0, 0.35])
    s = _norm_peak(fft_filter(s, hp=150), VO_REF_PEAK * _db(-19))
    return _fade_edges(np.column_stack([s, np.roll(s, 60)]), 6)


def make_whoosh() -> np.ndarray:
    dur = 0.45
    n = int(SAMPLE_RATE * dur)
    t = np.arange(n) / SAMPLE_RATE
    prog = np.clip(t / 0.25, 0, 1)
    cutoff = 300.0 * (5000.0 / 300.0) ** (prog ** 0.8)
    att = np.sin(0.5 * math.pi * np.minimum(t / 0.12, 1.0)) ** 2
    env = att * np.exp(-np.maximum(0, t - 0.12) * 6.0)
    chans = []
    for c in range(2):
        pn = _sweep_bands(n, 500 + 100 * c, cutoff, 200, 7000, "band")
        chans.append(pn * env)
    st = np.column_stack(chans).astype(np.float32)
    st = fft_filter(st, hp=150)
    st = _norm_peak(st, VO_REF_PEAK * _db(-18))
    return _fade_edges(st, 8)


def make_riser(dur: float = 1.5) -> np.ndarray:
    n = int(SAMPLE_RATE * dur)
    t = np.arange(n) / SAMPLE_RATE
    cutoff = 400.0 * (6000.0 / 400.0) ** (t / dur)
    # amplitude ramp 0 -> -18 dBFS-ish (relative), convex
    env = (t / dur) ** 2.2
    chans = []
    for c in range(2):
        pn = _sweep_bands(n, 900 + 100 * c, cutoff, 300, 9000, "hp")
        chans.append(pn * env)
    st = np.column_stack(chans).astype(np.float32)
    st = fft_filter(st, hp=250)
    st = _norm_peak(st, VO_REF_PEAK * _db(-20))
    st = reverb_tail(st, 0.3, 0.25)
    # soft tail fade
    st[-int(0.3 * SAMPLE_RATE):] *= np.linspace(1, 0, int(0.3 * SAMPLE_RATE))[:, None]
    return _fade_edges(st.astype(np.float32), 8)


SFX_MAKERS = {
    "click": make_tick,
    "tick": make_tick,
    "pop": make_pop,
    "chime": make_chime,
    "whoosh": make_whoosh,
    "riser": make_riser,
    "bell": make_bell,
}


# ---------------------------------------------------------------------- music
# Am9 - Fmaj7 - Cmaj7(add9) - G6/9 ; 2 bars each ; voicing root+5th+9th+3rd (+7th colour)
CHORDS = [
    {"name": "Am9",      "pad": [110.00, 164.81, 246.94, 261.63], "root": 55.00,  "arp": [220.00, 329.63, 493.88, 523.25]},
    {"name": "Fmaj7",    "pad": [174.61, 261.63, 392.00, 220.00], "root": 87.31,  "arp": [349.23, 523.25, 783.99, 440.00]},
    {"name": "Cmaj7add9", "pad": [130.81, 196.00, 293.66, 329.63], "root": 65.41, "arp": [261.63, 392.00, 587.33, 659.25]},
    {"name": "G6/9",     "pad": [196.00, 293.66, 440.00, 246.94], "root": 98.00,  "arp": [392.00, 587.33, 880.00, 493.88]},
]


def _saw_additive(freq: float, t: np.ndarray, lp: float = 1800.0) -> np.ndarray:
    """Band-limited saw with smooth rolloff around lp (additive, no aliasing)."""
    out = np.zeros_like(t)
    k = 1
    while freq * k < min(lp * 3, SAMPLE_RATE / 2 - 1000):
        out += (1.0 / k) / (1.0 + (freq * k / lp) ** 4) ** 0.5 * np.sin(2 * math.pi * freq * k * t)
        k += 1
    return out * (2 / math.pi)


def _add_wrap(buf: np.ndarray, snd: np.ndarray, start: int) -> None:
    """Add snd into buf starting at start, wrapping around the end (seamless loop)."""
    n = buf.shape[0]
    start %= n
    first = min(len(snd), n - start)
    buf[start:start + first] += snd[:first]
    if first < len(snd):
        rest = snd[first:]
        buf[: len(rest)] += rest


def _render_pad(chord: dict) -> np.ndarray:
    dur = 2 * BAR_S + 1.5  # body + release
    t = np.arange(int(dur * SAMPLE_RATE)) / SAMPLE_RATE
    env = np.minimum(1.0, t / 1.2)
    env = 0.5 * (1 - np.cos(math.pi * env))
    rel_start = 2 * BAR_S
    rel = np.where(t > rel_start, 0.5 * (1 + np.cos(math.pi * np.clip((t - rel_start) / 1.5, 0, 1))), 1.0)
    env = env * rel
    L = np.zeros_like(t)
    R = np.zeros_like(t)
    for ni, f in enumerate(chord["pad"]):
        for ci, cents in enumerate((-7, 0, 7)):
            ff = f * 2 ** (cents / 1200.0)
            s = _saw_additive(ff, t) * (1.0 if ci == 1 else 0.7)
            # slow stereo drift: each detuned voice leans a side
            pan = (ci - 1) * 0.55 + (0.15 if ni % 2 else -0.15)
            L += s * (1 - max(pan, 0))
            R += s * (1 + min(pan, 0))
    st = np.column_stack([L, R]) * env[:, None] / 20.0
    return st.astype(np.float32)


def _render_sub(chord: dict) -> np.ndarray:
    t = np.arange(int(1.2 * SAMPLE_RATE)) / SAMPLE_RATE
    env = np.minimum(1.0, t / 0.05) * np.exp(-t * 1.6) * np.clip((1.2 - t) / 0.15, 0, 1)
    s = (np.sin(2 * math.pi * chord["root"] * t) + 0.15 * np.sin(2 * math.pi * chord["root"] * 2 * t)) * env
    return np.column_stack([s, s]).astype(np.float32)


def _render_pluck(freq: float, vel: float, pan: float) -> np.ndarray:
    t = np.arange(int(0.35 * SAMPLE_RATE)) / SAMPLE_RATE
    env = np.minimum(1.0, t / 0.003) * np.exp(-t / 0.040) * 1.0
    # triangle via odd harmonics 1/k^2
    tri = sum(((-1) ** i) / ((2 * i + 1) ** 2) * np.sin(2 * math.pi * freq * (2 * i + 1) * t) for i in range(3)) * (8 / math.pi ** 2)
    s = (0.65 * np.sin(2 * math.pi * freq * t) + 0.35 * tri) * env * vel
    return np.column_stack([s * (1 - max(pan, 0)), s * (1 + min(pan, 0))]).astype(np.float32)


def _render_kick() -> np.ndarray:
    t = np.arange(int(0.20 * SAMPLE_RATE)) / SAMPLE_RATE
    f = 50 + 70 * np.exp(-t / 0.018)
    ph = 2 * math.pi * np.cumsum(f) / SAMPLE_RATE
    env = np.minimum(1.0, t / 0.002) * np.exp(-t / 0.055)
    s = np.sin(ph) * env
    return np.column_stack([s, s]).astype(np.float32)


def _render_hat(seed: int) -> np.ndarray:
    n = int(0.030 * SAMPLE_RATE)
    rng = np.random.default_rng(seed)
    x = fft_filter(rng.normal(0, 1, n).astype(np.float32), hp=7000)
    x *= np.exp(-np.arange(n) / SAMPLE_RATE / 0.008)
    return np.column_stack([x, x]).astype(np.float32)


def build_music_loop() -> np.ndarray:
    """80 s seamless stereo music loop, float32, unnormalised stems summed (pre master-bus)."""
    n = int(MUSIC_LOOP_S * SAMPLE_RATE)
    bar = lambda b: int(round(b * BAR_S * SAMPLE_RATE))
    eighth = int(round(BEAT_S / 2 * SAMPLE_RATE))
    beat = int(round(BEAT_S * SAMPLE_RATE))
    pad = np.zeros((n, 2), dtype=np.float32)
    sub = np.zeros((n, 2), dtype=np.float32)
    pluck = np.zeros((n, 2), dtype=np.float32)
    drums = np.zeros((n, 2), dtype=np.float32)
    rng = np.random.default_rng(96)

    pads = [_render_pad(c) for c in CHORDS]
    subs = [_render_sub(c) for c in CHORDS]
    kick = _render_kick()
    hats = [_render_hat(s) for s in range(4)]

    for b in range(0, LOOP_BARS, 2):
        ci = (b // 2) % 4
        _add_wrap(pad, pads[ci], bar(b))
        _add_wrap(sub, subs[ci], bar(b))
        _add_wrap(sub, subs[ci] * 0.0, bar(b))

    # pluck arp (8th notes), ping-pong pan; bar index is within the 32-bar loop
    last_bar = LOOP_BARS - 1
    for b in range(2, LOOP_BARS):          # enters at bar 3 (index 2), drops last bar
        if b == last_bar:
            continue
        ci = (b // 2) % 4
        notes = CHORDS[ci]["arp"]
        pattern = [0, 1, 2, 3, 2, 1, 2, 3]
        for k in range(8):
            f = notes[pattern[k]] * 2        # 2 octaves above pad register overall
            vel = 1.0 - 0.25 * rng.random()
            pan = -0.6 if k % 2 == 0 else 0.6
            _add_wrap(pluck, _render_pluck(f, vel, pan), bar(b) + k * eighth)
    # ping-pong echo at 0.375 s, opposite channel, wrap-safe
    echo_n = int(0.375 * SAMPLE_RATE)
    echo = np.roll(pluck[:, ::-1], echo_n, axis=0) * 0.38
    pluck = pluck + echo

    for b in range(2, LOOP_BARS):          # kick on beats 1 & 3 from bar 3
        for beat_i in (0, 2):
            _add_wrap(drums, kick * 1.0, bar(b) + beat_i * beat)
    for b in range(4, LOOP_BARS):          # hats on off-beats from bar 5
        for beat_i in range(4):
            _add_wrap(drums, hats[(b + beat_i) % 4] * 1.0, bar(b) + beat_i * beat + eighth)

    # stem balance (dB relative to the pad body)
    pad_peak = np.max(np.abs(pad)) + 1e-9
    pad = pad / pad_peak * 0.25
    sub = sub / (np.max(np.abs(sub)) + 1e-9) * 0.25 * _db(-18)
    pluck = pluck / (np.max(np.abs(pluck)) + 1e-9) * _db(-26)
    drums_k = np.zeros_like(drums)
    # kick/hat separate normalisation: soft kick -14 dBFS, hat -32 dBFS
    kk = np.zeros((n, 2), dtype=np.float32)
    hh = np.zeros((n, 2), dtype=np.float32)
    for b in range(2, LOOP_BARS):
        for beat_i in (0, 2):
            _add_wrap(kk, kick, bar(b) + beat_i * beat)
    for b in range(4, LOOP_BARS):
        for beat_i in range(4):
            _add_wrap(hh, hats[(b + beat_i) % 4], bar(b) + beat_i * beat + eighth)
    kk = kk / (np.max(np.abs(kk)) + 1e-9) * _db(-14)
    hh = hh / (np.max(np.abs(hh)) + 1e-9) * _db(-32)
    del drums_k, drums
    return pad + sub + pluck + kk + hh


def render_music_track(out_path: Path) -> Path:
    """Render, master-bus (HPF 40, -2 dB @300, limiter) and loudness-set the loop to MUSIC_TARGET_LUFS."""
    loop = build_music_loop()
    n = loop.shape[0]
    # filter on 3 tiled copies, keep the middle one -> seamless loop point
    tiled = np.concatenate([loop, loop, loop], axis=0)
    tmp_in = out_path.with_suffix(".tmp_in.wav")
    tmp_out = out_path.with_suffix(".tmp_out.wav")
    write_wav(tmp_in, np.clip(tiled, -0.99, 0.99))
    ffmpeg_filter_wav(tmp_in, tmp_out, "highpass=f=40,equalizer=f=300:t=q:w=1:g=-2")
    mid = read_wav_stereo(tmp_out)[n:2 * n]
    m = measure_loudness_array(mid)
    gain = _db(MUSIC_TARGET_LUFS - m)
    mid = mid * gain
    peak = float(np.max(np.abs(mid)))
    if peak > 0.7:  # music master limiter ~ -3 dBFS, gentle
        mid = np.tanh(mid / 0.7 * 0.9) / 0.9 * 0.7
    write_wav(out_path, mid.astype(np.float32))
    tmp_in.unlink(missing_ok=True)
    tmp_out.unlink(missing_ok=True)
    return out_path


def measure_loudness_array(x: np.ndarray) -> float:
    tmp = Path(__file__).resolve().parent / ".cache" / "_meas_tmp.wav"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    write_wav(tmp, np.clip(x, -0.999, 0.999))
    v = measure_loudness(tmp)["lufs"]
    tmp.unlink(missing_ok=True)
    return v
