"""Cached TTS voiceover (series voice, sentence-chunked), VO chain, SFX library, continuous music, mixing.

Public API used by engine.py (unchanged names):
    DEFAULT_VOICE, synthesize_voiceover_cached(), mix_scene_audio(), ensure_sfx_library()
New: AUDIO_VERSION, measure_loudness(), master_loudnorm()
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import edge_tts
import numpy as np

from . import CACHE_DIR
from . import audio_dsp as dsp
from .audio_dsp import SAMPLE_RATE, measure_loudness, read_wav_stereo as _read_wav_stereo, write_wav as _write_wav

AUDIO_VERSION = "audio-v2.0"   # include in scene cache keys

TTS_CACHE_DIR = CACHE_DIR / "tts"
SFX_CACHE_DIR = CACHE_DIR / "sfx"
MIX_CACHE_DIR = CACHE_DIR / "mix"

SERIES_VOICE = "en-US-AndrewMultilingualNeural"
SERIES_ALT_VOICE = "en-US-AvaMultilingualNeural"
FALLBACK_VOICES = [SERIES_VOICE, SERIES_ALT_VOICE, "en-ZA-LukeNeural"]
DEFAULT_VOICE = SERIES_VOICE
ALT_VOICE = SERIES_ALT_VOICE
SERIES_RATE = "+3%"
SERIES_PITCH = "-2Hz"
TTS_RETRIES = 8

# ---- calibrated fixed gains (see calibration notes in report) -----------------------------
VO_TARGET_LUFS = -15.0        # integrated loudness of each scene's VO file after chain+gain
MUSIC_TRIM_DB = 0.0           # global music trim on top of track level (-20 LUFS unducked)
DUCK_DB = 9.0                 # music reduction under speech
MASTER_TRIM_DB = 0.9          # fixed gain applied to final scene mix (calibrated for -14 LUFS concat)
LIMIT = 0.84                  # ~ -1.5 dBFS sample peak leaves headroom for true-peak/AAC

VO_CHAIN = (
    "highpass=f=85,lowpass=f=14000,"
    "equalizer=f=220:t=q:w=1.0:g=-2,equalizer=f=3200:t=q:w=1.2:g=2.5,equalizer=f=10000:t=h:w=4000:g=1.5,"
    "adeclick,deesser=i=0.45:m=0.5:f=0.5,"
    "acompressor=threshold=-20dB:ratio=3:attack=8:release=140:makeup=4:knee=4,"
    "aecho=0.8:0.9:42:0.07,"
    "alimiter=limit=0.89:attack=3:release=40"
)

_RESPELL = [
    (r"\bXero\b", "Zee-roh"),
    (r"\bSARS\b", "Sars"),
    (r"\bVAT201\b", "VAT two-oh-one"),
    (r"\bR\s?0\.00\b", "zero rand"),
    (r"\bPastel\b", "Pas-tel"),
    (r"taxcleanza\.com", "tax clean zah dot com"),
    (r"\s[\u2014\u2013]\s?", ". "),
    (r"[\u2014\u2013]", ", "),
]


def _ensure_dirs() -> None:
    for d in (TTS_CACHE_DIR, SFX_CACHE_DIR, MIX_CACHE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _tts_text(text: str) -> str:
    for pat, rep in _RESPELL:
        text = re.sub(pat, rep, text)
    return text


def _resolve_voice(voice: str | None) -> str:
    """Whole series uses one voice; legacy en-ZA voices from the catalog map to it."""
    return voice if voice == SERIES_ALT_VOICE else SERIES_VOICE


# ------------------------------------------------------------------ SFX library
def ensure_sfx_library() -> dict[str, Path]:
    """Generate and cache SFX + continuous music track. Keys: click,tick,whoosh,pop,chime,riser,bell,bed."""
    _ensure_dirs()
    paths: dict[str, Path] = {}
    for kind, maker in dsp.SFX_MAKERS.items():
        if kind == "tick":
            paths["tick"] = SFX_CACHE_DIR / "sfx_click_v2.wav"
            continue
        p = SFX_CACHE_DIR / f"sfx_{kind}_v2.wav"
        if not p.exists():
            _write_wav(p, maker())
        paths[kind] = p
    paths["tick"] = paths["click"]
    bed = SFX_CACHE_DIR / "music_96bpm_80s_v2.wav"
    if not bed.exists():
        dsp.render_music_track(bed)
    paths["bed"] = bed
    return paths


# -------------------------------------------------------------------------- TTS
def _split_chunks(text: str) -> list[tuple[str, float]]:
    """Split narration into (chunk_text, pause_after_s)."""
    text = re.sub(r"\s+", " ", text.strip())
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    chunks: list[tuple[str, str]] = []  # (text, kind)
    for s in sents:
        words = s.split()
        if len(words) > 18 and "," in s:
            parts = [p.strip() for p in re.split(r"(?<=,)\s+", s) if p.strip()]
            # merge tiny parts
            merged: list[str] = []
            for p in parts:
                if merged and len(merged[-1].split()) < 4:
                    merged[-1] += " " + p
                else:
                    merged.append(p)
            for i, p in enumerate(merged):
                chunks.append((p, "clause" if i < len(merged) - 1 else "sentence"))
        else:
            chunks.append((s, "sentence"))
    out: list[tuple[str, float]] = []
    for i, (c, kind) in enumerate(chunks):
        if i == len(chunks) - 1:
            pause = 0.0
        elif kind == "clause":
            pause = 0.12
        elif i == 0 and len(chunks) >= 3:
            pause = 0.45
        elif c.endswith("?"):
            pause = 0.32
        else:
            pause = 0.28
        out.append((c, pause))
    return out


async def _edge_save(text: str, voice: str, rate: str, pitch: str, mp3_path: Path) -> None:
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    got = False
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                f.write(chunk["data"])
                got = True
    if not got:
        raise RuntimeError("edge-tts returned no audio")


def _tts_chunk_wav(text: str, voice: str, rate: str, pitch: str) -> tuple[np.ndarray, str]:
    """Synthesize one chunk (cached). Returns trimmed stereo audio and the voice actually used."""
    spoken = _tts_text(text)
    v = voice
    key = hashlib.sha256(json.dumps({"t": spoken, "v": v, "r": rate, "p": pitch, "a": AUDIO_VERSION},
                                    sort_keys=True).encode()).hexdigest()[:20]
    wav = TTS_CACHE_DIR / f"c_{key}.wav"
    if wav.exists():
        return _read_wav_stereo(wav), v
    mp3 = TTS_CACHE_DIR / f"c_{key}.mp3"
    last_err: Exception | None = None
    # The Andrew Multilingual endpoint intermittently returns NoAudioReceived (observed ~50%); retry hard.
    for attempt in range(TTS_RETRIES):
        try:
            asyncio.run(_edge_save(spoken, v, rate, pitch, mp3))
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", str(SAMPLE_RATE),
                            "-ac", "2", str(wav)], check=True)
            arr = _trim(_read_wav_stereo(wav))
            _write_wav(wav, arr)
            return arr, v
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"TTS failed for {v}: {last_err}")


def _trim(arr: np.ndarray) -> np.ndarray:
    mono = np.max(np.abs(arr), axis=1)
    idx = np.where(mono > 0.010)[0]
    if len(idx) == 0:
        return arr
    s = max(0, int(idx[0]) - int(0.03 * SAMPLE_RATE))
    e = min(len(arr), int(idx[-1]) + int(0.06 * SAMPLE_RATE))
    out = arr[s:e].copy()
    k = min(int(0.010 * SAMPLE_RATE), len(out) // 4)
    if k > 1:
        r = np.linspace(0, 1, k)[:, None]
        out[:k] *= r
        out[-k:] *= r[::-1]
    return out


def _build_caption_cues(text, boundaries, lead_trim_s, speech_dur_s, speech_start_offset_s):
    """Split narration into 4-7 word caption chunks, synced to per-sentence boundaries."""
    cues: list[dict[str, Any]] = []
    if not boundaries:
        boundaries = [{"offset": lead_trim_s, "duration": speech_dur_s, "text": text}]
    for b in boundaries:
        b_start = max(0.0, b["offset"] - lead_trim_s) + speech_start_offset_s
        b_dur = max(0.2, b["duration"])
        words = b["text"].strip().split()
        if not words:
            continue
        groups: list[str] = []
        cur: list[str] = []
        for w in words:
            cand = " ".join(cur + [w])
            if cur and (len(cand) > 38 or len(cur) >= 6):
                groups.append(" ".join(cur))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            groups.append(" ".join(cur))
        total = sum(max(1, len(g)) for g in groups)
        tc = b_start
        for g in groups:
            gd = b_dur * max(1, len(g)) / total
            cues.append({"start": round(tc, 3), "end": round(tc + gd, 3), "text": g})
            tc += gd
    return cues


def synthesize_voiceover_cached(
    text: str,
    voice: str = DEFAULT_VOICE,
    rate: str = "+7%",       # accepted for compatibility; series rate is fixed (SERIES_RATE)
    lead_in_s: float = 0.25,
    tail_pad_s: float = 0.45,
) -> dict[str, Any]:
    """Return processed VO WAV (chain + fixed gain baked in), duration, and timed caption cues."""
    _ensure_dirs()
    voice = _resolve_voice(voice)
    key = hashlib.sha256(json.dumps({"text": text, "voice": voice, "rate": SERIES_RATE, "pitch": SERIES_PITCH,
                                     "chain": VO_CHAIN, "tgt": VO_TARGET_LUFS, "a": AUDIO_VERSION},
                                    sort_keys=True).encode()).hexdigest()[:16]
    wav_fx = TTS_CACHE_DIR / f"vo_{key}.wav"
    meta_path = TTS_CACHE_DIR / f"vo_{key}.json"

    if wav_fx.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        chunks = _split_chunks(text)
        # whole script uses ONE voice; fall back to the next voice only if every retry fails
        used_voice = voice
        for used_voice in [voice] + [v for v in FALLBACK_VOICES if v != voice]:
            pieces: list[np.ndarray] = []
            boundaries: list[dict[str, Any]] = []
            cursor = 0
            try:
                for ctext, pause in chunks:
                    arr, _ = _tts_chunk_wav(ctext, used_voice, SERIES_RATE, SERIES_PITCH)
                    boundaries.append({"type": "SentenceBoundary", "offset": cursor / SAMPLE_RATE,
                                       "duration": len(arr) / SAMPLE_RATE, "text": ctext})
                    pieces.append(arr)
                    cursor += len(arr)
                    if pause > 0:
                        n = int(pause * SAMPLE_RATE)
                        pieces.append(np.zeros((n, 2), dtype=np.float32))
                        cursor += n
                break
            except RuntimeError as e:
                print(f"[audio] {e}; trying next voice", flush=True)
        else:
            raise RuntimeError("TTS failed for all fallback voices")
        raw = np.concatenate(pieces, axis=0) if pieces else np.zeros((SAMPLE_RATE // 2, 2), dtype=np.float32)
        raw_path = TTS_CACHE_DIR / f"vo_{key}_raw.wav"
        fx_path = TTS_CACHE_DIR / f"vo_{key}_fx.wav"
        _write_wav(raw_path, raw)
        dsp.ffmpeg_filter_wav(raw_path, fx_path, VO_CHAIN)
        loud = measure_loudness(fx_path)["lufs"]
        gain_db = float(np.clip(VO_TARGET_LUFS - loud, -12.0, 18.0))
        fx = _read_wav_stereo(fx_path) * dsp._db(gain_db)
        _write_wav(wav_fx, np.clip(fx, -0.98, 0.98))
        raw_path.unlink(missing_ok=True)
        fx_path.unlink(missing_ok=True)
        meta = {"lead_trim": 0.0, "speech_dur": len(raw) / SAMPLE_RATE, "boundaries": boundaries,
                "voice": used_voice, "chain_lufs": loud, "gain_db": gain_db}
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    speech_dur = float(meta["speech_dur"])
    total_dur = max(2.2, lead_in_s + speech_dur + tail_pad_s)
    cues = _build_caption_cues(text, meta["boundaries"], float(meta["lead_trim"]), speech_dur, lead_in_s)
    return {"wav_path": wav_fx, "speech_dur": speech_dur, "total_dur": total_dur,
            "lead_in_s": lead_in_s, "cues": cues, "key": key, "voice": meta.get("voice", voice)}


# ------------------------------------------------------------------------- mix
def _smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _speech_presence(vo: np.ndarray, vo_start: int, n: int) -> np.ndarray:
    """Per-sample 0..1 'speech present' envelope with attack/release smoothing (no peak pumping)."""
    hop = int(0.010 * SAMPLE_RATE)
    nb = (n + hop - 1) // hop
    mono = np.zeros(nb * hop, dtype=np.float32)
    seg = np.mean(vo ** 2, axis=1)
    e = min(n, vo_start + len(seg)) - vo_start
    if e > 0:
        mono[vo_start:vo_start + e] = seg[:e]
    rms = np.sqrt(mono.reshape(nb, hop).mean(axis=1))
    level_db = 20 * np.log10(rms + 1e-9)
    target = _smoothstep((level_db - (-48.0)) / 10.0)      # -48 dB..-38 dB -> 0..1
    # bridge short gaps (<=180ms) so inter-word pauses don't release the duck
    k = 18
    target = np.array([target[max(0, i - k):i + 1].max() for i in range(nb)])
    # lookahead 40 ms: duck starts before the word
    la = 4
    target = np.concatenate([target[la:], np.zeros(la)])
    a_att = 1 - np.exp(-0.010 / 0.060)
    a_rel = 1 - np.exp(-0.010 / 0.450)
    y = np.zeros(nb)
    cur = 0.0
    for i in range(nb):
        a = a_att if target[i] > cur else a_rel
        cur += a * (target[i] - cur)
        y[i] = cur
    xs = (np.arange(nb) + 0.5) * hop
    return np.interp(np.arange(n), xs, y).astype(np.float32)


def mix_scene_audio(
    vo_info: dict[str, Any],
    total_dur: float,
    sfx_events: list[dict[str, Any]],
    bed_offset_s: float = 0.0,
    music_gain: float = 0.11,
    riser_end: bool = False,
    is_last: bool = False,
) -> Path:
    """Mix VO + SFX + continuously-indexed music (offset = running video time) into a cached WAV.

    Gains are fixed (not per-scene normalised) so concatenated scenes stay level-consistent.
    riser_end: add a 1.5 s riser ending 0.15 s before the scene end (use for scenes that are not last).
    is_last: fade music over final 1.5 s and add the resolving bell (use for the CTA/final scene).
    music_gain is relative: 0.11 (the legacy default) = nominal level.
    """
    sfx_paths = ensure_sfx_library()
    payload = {"v": AUDIO_VERSION, "vo": vo_info["key"], "lead": round(vo_info["lead_in_s"], 3),
               "dur": round(total_dur, 3), "sfx": sfx_events, "off": round(bed_offset_s, 3),
               "mg": music_gain, "riser": riser_end, "last": is_last,
               "g": [VO_TARGET_LUFS, DUCK_DB, MUSIC_TRIM_DB, MASTER_TRIM_DB, LIMIT]}
    h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    out_wav = MIX_CACHE_DIR / f"mix_{h}.wav"
    if out_wav.exists():
        return out_wav

    n = int(round(total_dur * SAMPLE_RATE))
    vo_arr = _read_wav_stereo(Path(vo_info["wav_path"]))
    vo_start = int(round(vo_info["lead_in_s"] * SAMPLE_RATE))
    vo_bus = np.zeros((n, 2), dtype=np.float32)
    e = min(n, vo_start + len(vo_arr))
    if e > vo_start:
        vo_bus[vo_start:e] = vo_arr[: e - vo_start]

    # --- music: continuous track indexed by video time, smooth sidechain-style duck ---
    bed = _read_wav_stereo(sfx_paths["bed"])
    idx = (np.arange(n) + int(round(bed_offset_s * SAMPLE_RATE))) % len(bed)
    music = bed[idx]
    pres = _speech_presence(vo_arr, vo_start, n)
    # force duck back to zero by scene end so scene joins are continuous
    tail = int(0.35 * SAMPLE_RATE)
    if n > tail:
        pres[-tail:] *= (1 - _smoothstep(np.linspace(0, 1, tail)))
    duck = 10 ** (-(DUCK_DB * pres) / 20.0)
    mus_gain = (music_gain / 0.11) * dsp._db(MUSIC_TRIM_DB)
    music = music * (duck * mus_gain)[:, None]
    mix = vo_bus + music

    # --- SFX ---
    cache: dict[str, np.ndarray] = {}
    gmask = pres > 0.5

    def add(kind: str, t_s: float, amp: float = 1.0, pan: float = 0.0) -> None:
        if kind not in sfx_paths:
            return
        arr = cache.setdefault(kind, _read_wav_stereo(sfx_paths[kind]))
        s = int(round(t_s * SAMPLE_RATE))
        if s < 0 or s >= n:
            return
        end = min(n, s + len(arr))
        seg = arr[: end - s] * amp
        seg = seg * np.array([1 - max(pan, 0), 1 + min(pan, 0)], dtype=np.float32)
        mix[s:end] += seg

    for ev in sfx_events:
        kind = ev.get("kind", "pop")
        if kind not in sfx_paths:
            continue
        t_s = float(ev.get("t", 0.0))
        amp = float(np.clip((float(ev.get("gain", 0.35)) / 0.35) ** 0.5, 0.6, 1.6))
        pan = 0.0
        if kind in ("click", "tick", "pop"):
            r = int(hashlib.md5(f"{kind}{t_s:.3f}".encode()).hexdigest()[:4], 16) / 65535.0
            pan = (r - 0.5) * 0.2            # +/-10 %
        if kind in ("click", "tick", "pop", "chime"):
            si = int(t_s * SAMPLE_RATE)
            if 0 <= si < n and gmask[si]:     # nudge off a spoken word, max +/-100 ms
                for off in range(1, 11):
                    for sgn in (1, -1):
                        j = si + sgn * off * int(0.010 * SAMPLE_RATE)
                        if 0 <= j < n and not gmask[j]:
                            t_s += sgn * off * 0.010
                            break
                    else:
                        continue
                    break
        add(kind, t_s, amp, pan)

    if riser_end and not is_last:
        r_len = 1.5
        t0 = max(0.0, total_dur - 0.15 - r_len)
        add("riser", t0, 1.0)
    if is_last:
        add("bell", max(0.0, total_dur - 1.6), 1.0)
        fade_n = min(n, int(1.5 * SAMPLE_RATE))
        mix[-fade_n:] = mix[-fade_n:] * 1.0  # VO untouched
        music_fade = np.ones(n, dtype=np.float32)
        music_fade[-fade_n:] = np.linspace(1, 0, fade_n)
        # remove un-faded music contribution, re-add faded (keeps VO/SFX intact)
        mix -= music
        mix += music * music_fade[:, None]

    mix *= dsp._db(MASTER_TRIM_DB)
    tmp = MIX_CACHE_DIR / f"tmp_{h}.wav"
    _write_wav(tmp, np.clip(mix, -0.999, 0.999))
    dsp.ffmpeg_filter_wav(tmp, out_wav, f"alimiter=limit={LIMIT}:attack=5:release=60:level=false")
    tmp.unlink(missing_ok=True)
    return out_wav


def master_loudnorm(in_path: Path | str, out_path: Path | str, target_i: float = -14.0, tp: float = -1.0) -> dict[str, Any]:
    """Optional two-pass loudnorm for a full-video audio/video file's audio (not used by per-scene mixes)."""
    res = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", "-i", str(in_path), "-vn", "-af",
                          f"loudnorm=I={target_i}:TP={tp}:LRA=7:print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, re.S)
    if not m:
        raise RuntimeError("loudnorm pass 1 failed")
    j = json.loads(m.group(0))
    af = (f"loudnorm=I={target_i}:TP={tp}:LRA=7:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,"
          f"alimiter=limit=0.89:level=false")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(in_path), "-vn", "-af", af, "-ar", "48000",
                    "-c:a", "aac", "-b:a", "256k", str(out_path)], check=True)
    return measure_loudness(out_path)
