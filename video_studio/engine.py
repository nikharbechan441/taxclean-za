"""Incremental content-addressed video rendering and lossless FFmpeg concat engine (v2)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import cv2

from . import ASSETS_DIR, CACHE_DIR, OUTPUT_DIR, STUDIO_DIR, WEBSITE_DIR
from . import audio as _audio
from .audio import DEFAULT_VOICE, mix_scene_audio, synthesize_voiceover_cached
from .compositor import TRANSITION_FRAMES, build_scene_frame_generator, generate_youtube_thumbnail

ENGINE_VERSION = "v2.0"
AUDIO_VERSION = getattr(_audio, "AUDIO_VERSION", "audio-v0")
SCENE_CACHE_DIR = CACHE_DIR / "scenes"

PRESETS = {
    "draft": {"width": 1280, "height": 720, "fps": 30, "amf_quality": "speed", "qvbr": "26", "x264_crf": "24"},
    "master": {"width": 1920, "height": 1080, "fps": 30, "amf_quality": "balanced", "qvbr": "19", "x264_crf": "18"},
}

_AMF_AVAILABLE: bool | None = None
_CODE_HASH: str | None = None


def _code_hash() -> str:
    """Hash of the drawing code so any compositor/engine edit invalidates scene renders."""
    global _CODE_HASH
    if _CODE_HASH is None:
        h = hashlib.sha256()
        for name in ("compositor.py", "gfx.py", "engine.py"):
            h.update((STUDIO_DIR / name).read_bytes())
        _CODE_HASH = h.hexdigest()[:10]
    return _CODE_HASH


def has_h264_amf() -> bool:
    """Detect whether AMD Radeon h264_amf hardware encoder works on this host."""
    global _AMF_AVAILABLE
    if _AMF_AVAILABLE is not None:
        return _AMF_AVAILABLE
    try:
        res = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=640x360:d=0.2",
                "-c:v", "h264_amf", "-f", "null", "NUL" if os.name == "nt" else "/dev/null",
            ],
            capture_output=True,
            timeout=10,
        )
        _AMF_AVAILABLE = res.returncode == 0
    except Exception:
        _AMF_AVAILABLE = False
    return _AMF_AVAILABLE


def _asset_fingerprint(rel_path: str | None) -> str:
    if not rel_path:
        return ""
    for base in (Path("."), CACHE_DIR / "site_shots", ASSETS_DIR, WEBSITE_DIR):
        cand = base / rel_path
        if cand.exists():
            st = cand.stat()
            return f"{cand.name}:{st.st_size}:{int(st.st_mtime)}"
    return rel_path


def _scene_assets(scene: dict[str, Any]) -> list[str]:
    p = scene.get("payload", {})
    out = [p.get("screenshot")]
    if p.get("visual"):
        out.append(p["visual"].get("screenshot"))
    for c in p.get("cards", []):
        if isinstance(c, dict) and c.get("shot"):
            out.append(c["shot"].get("screenshot"))
    return [_asset_fingerprint(a) for a in out if a]


def _fmt_ts(sec: float) -> str:
    total = int(round(sec))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def _scene_cache_key(
    scene: dict[str, Any],
    preset_name: str,
    scene_idx: int,
    total_scenes: int,
    voice: str,
    rate: str,
    bed_offset_s: float,
    prev_key: str | None,
) -> str:
    payload = {
        "engine": ENGINE_VERSION,
        "audio": AUDIO_VERSION,
        "code": _code_hash(),
        "preset": preset_name,
        "scene": scene,
        "scene_idx": scene_idx,
        "total_scenes": total_scenes,
        "voice": voice,
        "rate": rate,
        "bed_offset_s": round(bed_offset_s, 2),
        "assets": _scene_assets(scene),
        # the in-scene transition renders the previous scene's last frame
        "prev": prev_key if scene.get("transition_in") else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:20]


def render_scene(
    scene: dict[str, Any],
    preset_name: str,
    scene_idx: int,
    total_scenes: int,
    voice: str,
    rate: str,
    bed_offset_s: float,
    prev_key: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Render (or fetch cached) single scene MP4 segment with hardware acceleration."""
    SCENE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    preset = PRESETS[preset_name]
    w, h, fps = preset["width"], preset["height"], preset["fps"]

    key = _scene_cache_key(scene, preset_name, scene_idx, total_scenes, voice, rate, bed_offset_s, prev_key)
    mp4_path = SCENE_CACHE_DIR / f"scene_{key}.mp4"
    meta_path = SCENE_CACHE_DIR / f"scene_{key}.json"
    last_path = SCENE_CACHE_DIR / f"scene_{key}_last.png"

    if not force and mp4_path.exists() and meta_path.exists() and last_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return {"mp4_path": mp4_path, "duration": float(meta["duration"]), "cached": True, "key": key, "last": last_path}

    t0 = time.perf_counter()
    # 1. Cached voiceover + timed captions
    vo_info = synthesize_voiceover_cached(
        text=scene["narration"],
        voice=scene.get("voice", voice),
        rate=scene.get("rate", rate),
        lead_in_s=float(scene.get("lead_in_s", 0.25)),
        tail_pad_s=float(scene.get("tail_pad_s", 0.45)),
    )
    total_dur = max(float(scene.get("min_duration", 0.0)), float(vo_info["total_dur"]))
    n_frames = max(1, int(round(total_dur * fps)))
    exact_dur = n_frames / float(fps)

    # 2. Frame generator (needs the previous scene's last frame for the in-scene transition)
    prev_last = None
    if scene.get("transition_in") and prev_key:
        pl = SCENE_CACHE_DIR / f"scene_{prev_key}_last.png"
        if pl.exists():
            prev_last = cv2.imread(str(pl))
    _, gen_frame = build_scene_frame_generator(
        scene=scene,
        w=w,
        h=h,
        fps=fps,
        duration_s=exact_dur,
        cues=vo_info["cues"],
        video_progress_start=scene_idx / float(total_scenes),
        video_progress_end=(scene_idx + 1) / float(total_scenes),
        prev_last=prev_last,
    )
    gmeta = getattr(gen_frame, "meta", {}) or {}

    # 3. Audio: VO + SFX + continuous music (riser into the next cut, resolve on the last scene)
    sfx_events = list(scene.get("sfx", []))
    if scene_idx > 0 and not any(e.get("kind") == "whoosh" for e in sfx_events):
        sfx_events.insert(0, {"kind": "whoosh", "t": 0.0, "gain": 0.6})
    for ct in gmeta.get("clicks", []):
        sfx_events.append({"kind": "click", "t": float(ct), "gain": 0.6})
    for tt in gmeta.get("ticks", []):
        sfx_events.append({"kind": "tick", "t": float(tt), "gain": 0.4})
    for tt in gmeta.get("chimes", []):
        sfx_events.append({"kind": "chime", "t": float(tt), "gain": 0.4})
    audio_wav = mix_scene_audio(
        vo_info=vo_info,
        total_dur=exact_dur,
        sfx_events=sfx_events,
        bed_offset_s=bed_offset_s,
        music_gain=float(scene.get("music_gain", 0.11)),
        riser_end=(scene_idx < total_scenes - 1),
        is_last=(scene_idx == total_scenes - 1),
    )

    use_amf = has_h264_amf()
    vcodec_args = (
        [
            "-c:v", "h264_amf",
            "-quality", preset["amf_quality"],
            "-rc", "qvbr",
            "-qvbr_quality_level", preset["qvbr"],
            "-g", str(fps * 2),
        ]
        if use_amf
        else [
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", preset["x264_crf"],
            "-g", str(fps * 2),
        ]
    )

    tmp_mp4 = SCENE_CACHE_DIR / f"tmp_{key}.mp4"
    err_log = SCENE_CACHE_DIR / f"err_{key}.log"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{w}x{h}",
        "-r", str(fps),
        "-i", "pipe:0",
        "-i", str(audio_wav),
        *vcodec_args,
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "256k",
        "-ar", "48000",
        "-ac", "2",
        "-shortest",
        "-movflags", "+faststart",
        str(tmp_mp4),
    ]

    last_frame = None
    with open(err_log, "w", encoding="utf-8") as ef:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=ef)
        assert proc.stdin is not None
        try:
            for fi in range(n_frames):
                fr = gen_frame(fi)
                if fi == n_frames - 1:
                    last_frame = fr.copy()
                proc.stdin.write(fr.tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        ret = proc.wait()
    stderr_out = err_log.read_text(encoding="utf-8", errors="replace") if err_log.exists() else ""
    if err_log.exists():
        err_log.unlink()
    if ret != 0:
        raise RuntimeError(f"FFmpeg scene encode failed ({ret}): {stderr_out}")

    if last_frame is not None:
        cv2.imwrite(str(last_path), last_frame, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    tmp_mp4.replace(mp4_path)
    meta_path.write_text(json.dumps({"duration": exact_dur, "frames": n_frames, "amf": use_amf}), encoding="utf-8")
    elapsed = time.perf_counter() - t0
    return {"mp4_path": mp4_path, "duration": exact_dur, "cached": False, "render_s": elapsed, "key": key, "last": last_path}


def _build_chapters(scenes: list[dict[str, Any]], durations: list[float]) -> list[str]:
    """YouTube chapters: first at 00:00, each at least 10s (shorter ones are folded into the previous)."""
    starts: list[tuple[float, str]] = []
    cur_t = 0.0
    for sc, d in zip(scenes, durations):
        if sc.get("chapter_title"):
            starts.append((cur_t, sc["chapter_title"]))
        cur_t += d
    total = cur_t
    keep: list[tuple[float, str]] = []
    for i, (t, name) in enumerate(starts):
        nxt = starts[i + 1][0] if i + 1 < len(starts) else total
        if nxt - t >= 10.0 or not keep and i == 0:
            keep.append((t, name))
    if keep and keep[0][0] > 0:
        keep[0] = (0.0, keep[0][1])
    return [f"{_fmt_ts(t)} {name}" for t, name in keep]


def render_video(video_spec: dict[str, Any], preset_name: str = "master", force: bool = False) -> dict[str, Any]:
    """Render all dirty scenes for a video, lossless-concat into MP4, and emit thumbnail + metadata."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    vid = video_spec["id"]
    scenes = video_spec["scenes"]
    voice = video_spec.get("voice", DEFAULT_VOICE)
    rate = video_spec.get("rate", "+2%")

    t_start = time.perf_counter()
    rendered: list[dict[str, Any]] = []
    bed_cursor = 0.0
    hits = 0
    misses = 0
    prev_key: str | None = None

    for idx, sc in enumerate(scenes):
        res = render_scene(
            scene=sc,
            preset_name=preset_name,
            scene_idx=idx,
            total_scenes=len(scenes),
            voice=voice,
            rate=rate,
            bed_offset_s=bed_cursor,
            prev_key=prev_key,
            force=force,
        )
        prev_key = res["key"]
        bed_cursor += res["duration"]
        label = sc.get("chapter_title") or sc.get("chapter_pill") or sc["template"]
        if res["cached"]:
            hits += 1
            print(f"  [{vid}] Scene {idx+1}/{len(scenes)} ({label}) -> CACHE HIT ({res['duration']:.2f}s)", flush=True)
        else:
            misses += 1
            print(f"  [{vid}] Scene {idx+1}/{len(scenes)} ({label}) -> RENDERED in {res['render_s']:.2f}s ({res['duration']:.2f}s)", flush=True)
        rendered.append(res)

    # Lossless stream-copy concatenation
    suffix = "_DRAFT" if preset_name == "draft" else ""
    out_mp4 = OUTPUT_DIR / f"{vid}{suffix}.mp4"
    concat_txt = SCENE_CACHE_DIR / f"concat_{vid}_{preset_name}.txt"
    lines = [f"file '{r['mp4_path'].as_posix()}'" for r in rendered]
    concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_txt),
            "-c", "copy",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
    )

    durations = [r["duration"] for r in rendered]
    cur_t = sum(durations)
    chapters = _build_chapters(scenes, durations)

    # Thumbnail + YouTube SEO metadata pack
    thumb_path = OUTPUT_DIR / f"{vid}_thumbnail.jpg"
    generate_youtube_thumbnail(thumb_path, video_spec["thumbnail"])

    yt = video_spec["youtube"]
    meta_md = OUTPUT_DIR / f"{vid}_youtube_metadata.md"
    tags_str = ", ".join(yt["tags"])
    chapters_str = "\n".join(chapters)
    meta_content = f"""# {yt['title']}

## Upload Checklist
- **Video File:** `{out_mp4.name}` ({cur_t:.1f}s)
- **Thumbnail (1280x720):** `{thumb_path.name}`
- **Category:** Science & Technology / Education
- **Playlist:** {yt['playlist']}

## Title (Copy-Paste)
{yt['title']}

## Description (Copy-Paste)
{yt['description']}

### Chapters
{chapters_str}

### Try TaxClean Free in Your Browser (2 Free Statements, up to 5 pages each)
- Convert PDFs now: https://taxcleanza.com
- Pricing: https://taxcleanza.com/#pricing
- Support and practice enquiries: sales@taxcleanza.com

## Pinned Comment (Copy-Paste After Publishing)
{yt['pinned_comment']}

## Tags
{tags_str}
"""
    meta_md.write_text(meta_content, encoding="utf-8")

    total_elapsed = time.perf_counter() - t_start
    return {
        "id": vid,
        "mp4": out_mp4,
        "thumbnail": thumb_path,
        "metadata": meta_md,
        "duration_s": cur_t,
        "cache_hits": hits,
        "rendered_scenes": misses,
        "elapsed_s": total_elapsed,
        "chapters": chapters,
    }
