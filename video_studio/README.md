# TaxClean Fast Incremental Video Studio (v2)

Web-only product (taxcleanza.com). Hardware-accelerated (`h264_amf` GPU + lossless `ffmpeg -c copy` concatenation), content-addressed
scene-cached YouTube production suite: 5 videos, thumbnails and SEO metadata.

## What is in the box
| File | Role |
|---|---|
| `catalog.py` | Scripts (one voice, claims checked against `website/index.html`), scene splits, screenshot regions, thumbnails, YouTube metadata |
| `compositor.py` | Templates (`hook_hero`, `ui_spotlight`, `comparison_split`, `workflow_bento`, `cta_endcard`), captions, transitions, thumbnails |
| `gfx.py` | Design tokens, easing library, premultiplied layers + cv2 blits, tracked/gradient text, cards, backdrop, icons, browser frame |
| `engine.py` | Per-scene SHA-256 cache, AMF encode, lossless concat, chapters, metadata |
| `capture_site_ui.py` | Playwright capture of real UI states at 2x DPR (3840x2160) |
| `audio.py`, `audio_dsp.py` | Voice, music, SFX, loudness (separate owner) |
| `direction/` | Art, motion and script/sound direction specs |

## Visual system
- Dark launch-film look: dot grid + glows + grain + vignette backdrop with slow ambient drift, elevated cards (shadow, gradient border), Segoe UI Black/Bold/Semibold type scale with tracking.
- UI scenes show a **browser-chrome window** with a **zoom-to-region camera** (arrival push, in/out quart moves, micro-drift), dimmed non-focus area + emerald highlight, Bezier cursor with overshoot and click ripples, check draw-on, right-rail callout card with connector.
- Every UI scene is split into shots/sub-beats so something changes at least every ~3 seconds.
- Transitions are rendered **inside** each scene's first frames from the previous scene's last frame (`wipe`, `whip`, `scale`, `match`), so `concat -c copy` stays lossless and cache-safe.
- Frosted lower-third captions (whole phrases, key words in emerald). End card leaves the YouTube end-screen zone clear.

## Caching
Scene key = SHA-256 of engine version, audio version, hash of `compositor.py`/`gfx.py`/`engine.py`, the scene spec, preset, screenshot fingerprints, music offset and (for scenes with a transition) the previous scene's key. TTS and music are cached separately in `.cache/tts` and `.cache/mix`.

## Commands
```bash
python -m video_studio.cli --list
python -m video_studio.cli --video intro_01_channel_trailer --preset draft   # 720p review
python -m video_studio.cli --all --preset master                             # 1080p masters + thumbnails + metadata
python -m video_studio.cli --all --preset master --refresh-shots            # re-capture screenshots first
python -m video_studio.capture_site_ui                                       # capture only
```
Output goes to `youtube_videos/`.
