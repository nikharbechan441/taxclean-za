"""Standalone audio self-test: python -m video_studio.audio_selftest [sfx|mix]"""
import sys
import time
from pathlib import Path

import numpy as np

from . import audio as A
from . import audio_dsp as dsp

SCENES = [
    "It's Sunday night. You're retyping a bank statement into Excel. One wrong digit, and the whole month doesn't balance.",
    "TaxClean turns that PDF into a clean spreadsheet. In your browser. The statement stays on your machine.",
    "Every line is checked against the running balance. It matches to zero rand, or it tells you where it doesn't.",
    "Then export to Excel, Xero, Sage Pastel or QuickBooks. Build your VAT201 working paper. Check up to fifty payment slips at once.",
    "Your first two statements are free. Try it at taxcleanza.com.",
]
SFX = [
    [{"kind": "click", "t": 0.5, "gain": 0.55}],
    [{"kind": "chime", "t": 1.2, "gain": 0.35}],
    [{"kind": "pop", "t": 1.6, "gain": 0.3}],
    [{"kind": "pop", "t": 0.4, "gain": 0.3}, {"kind": "pop", "t": 1.0, "gain": 0.3}],
    [{"kind": "chime", "t": 0.3, "gain": 0.35}],
]


def run_mix(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    cursor = 0.0
    paths = []
    for i, text in enumerate(SCENES):
        t0 = time.time()
        vo = A.synthesize_voiceover_cached(text)
        dur = max(vo["total_dur"], 4.0)
        dur = round(dur * 30) / 30.0
        ev = list(SFX[i])
        if i > 0:
            ev.insert(0, {"kind": "whoosh", "t": 0.0, "gain": 0.28})
        p = A.mix_scene_audio(vo, dur, ev, bed_offset_s=cursor,
                              riser_end=i < len(SCENES) - 1, is_last=i == len(SCENES) - 1)
        m = A.measure_loudness(vo["wav_path"])
        print(f"scene {i+1}: dur {dur:.2f}s voice={vo['voice']} VO {m['lufs']:.1f} LUFS  mix {A.measure_loudness(p)}  ({time.time()-t0:.1f}s)")
        cursor += dur
        paths.append(p)
    full = np.concatenate([dsp.read_wav_stereo(p) for p in paths], axis=0)
    out = out_dir / "selftest_concat.wav"
    dsp.write_wav(out, full)
    print("CONCAT", len(full) / dsp.SAMPLE_RATE, "s", A.measure_loudness(out))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "mix"
    if mode == "sfx":
        P = A.ensure_sfx_library()
        for k, v in P.items():
            print(k, v.name, A.measure_loudness(v))
    else:
        run_mix(Path(__file__).resolve().parent / ".cache" / "selftest")
