# TaxClean Motion Direction (web-only, taxcleanza.com) — 30 fps, cache-per-scene preserved

## 0. Diagnosis (from frames @0.5fps over howto_01 + compositor.py/catalog.py/engine.py)
1. **Dead time**: hook_hero/comparison/bento/cta freeze into `settled_canvas` after ~1.5s; hook is ~9.6s of a frozen title card (howto_01 0-9.6s). Scenes are audio-length (8-14s) with one slow zoom 1.0->1.24 and nothing else.
2. **Cadence**: howto_01 has only ~7 scene cuts in 62s (avg ~9s). Target 2-4s between visual events.
3. **Transitions**: engine does lossless `concat` = hard cut only. No match cut, no mask wipe, no whip.
4. **Easing**: only ease_out_cubic / in_out_cubic / out_back. All entrances use the same curve and a linear-ish fade; stagger 0.25-0.35s identical everywhere -> robotic. Camera uses symmetric in-out over the whole scene (slow floaty drift, no decisive move).
5. **Cursor**: starts at t=0.35 regardless of narration, sine arc fixed -45px, no overshoot/settle, no hover state, no click-down scale, ripple is a single thin ring; cursor fades in at fixed spot.
6. **UI scenes are a flat screenshot in a window**: no region highlight, no dimming of non-focus area, callout is the only emphasis, no zoom-to-region synced to narration.
7. **No ambient loop**: backdrop is static; nothing moves after settle. No count-ups, progress/check animations, kinetic type (headline fades as one block).
8. **Per-frame cost**: `backdrop.copy()` + full-frame `settled_canvas.copy()` every frame; fine, but warpAffine on window-size image is the main cost. Keep.

## 1. Easing library (replace/extend ease_* in compositor.py; all take x, clamp to [0,1])
```
clamp(x)=min(1,max(0,x))
out_expo(x)   = 1 if x>=1 else 1-2**(-10x)          # UI entrances, default
out_quart(x)  = 1-(1-x)**4                           # text, count-ups
in_out_quart(x)= 8x^4 if x<.5 else 1-(-2x+2)^4/2     # camera moves
out_back(x,s=1.4) = 1+(s+1)(x-1)^3+s(x-1)^2          # pills/badges only (s=1.2-1.7)
spring(x)= 1-exp(-6x)*cos(9x)  (x in 0..1; settles ~0.9)  # callout / cursor-settle
smoothstep5(x)=6x^5-15x^4+10x^3                       # ambient loops/cam ease
```
Rule: **fast attack, long settle**. Fade opacity uses out_quart over 60% of the move duration (opacity finishes before position). Never reuse one curve for >2 elements in a scene.

## 2. Frame budgets and stagger (30 fps)
| Element | Dur (f) | Curve | Offset/Move |
|---|---|---|---|
| Chapter pill / kicker | 10 | out_back s=1.3 | y +16px -> 0 |
| Headline word (kinetic) | 12 | out_expo | y +34px, x-scale 0.96->1, stagger **3f/word** (+1f jitter pattern 3,2,4,3) |
| Subline | 14 | out_quart | start 8f after last headline word |
| Chip / card / row | 14 | out_expo + 6f opacity-lead | stagger **5f**, then 4f, 4f (decelerating cadence: 6,5,4,4) |
| Callout card | 18 | spring | from +40px x, scale 0.94->1; exit 8f in_out_quart before scene end |
| Click ripple | 18 | out_expo | 2 rings: r 8->52px (18f) and r 8->80px (24f, delay 3f), alpha 0.9->0 |
| Highlight box draw-on | 12 | out_expo | stroke grows from corner; fill pulse once (alpha .0->.18->.10, 20f) |
Follow-through: after entrance, every element does a 20f 1.5% scale breathe is NOT used; instead only "settle" overshoot via out_back. Avoid y-offset > 40px (reads cheap).

## 3. Kinetic typography (hook_hero, cta, bento titles) — cheap
Pre-render each word as its own `_pack_layer(crop_bbox=True)` (one-off cache cost). Per frame: blit N small word layers with per-word y/opacity; ~5-8 tiny blits. Key words (numbers, "R0.00", "Zero Upload") get emerald color + a 10f scale pop 1.0->1.08->1.0 (precompute 3 scaled layers: 1.0/1.04/1.08, pick by index; no per-frame resize). Under-line wipe: precomputed 6px bar layer revealed by slicing width (numpy slice) over 14f out_expo.

## 4. Camera (ui_spotlight) — replace single 1.0->1.24 in-out drift with 2-3 keyframe moves
Payload: `cam: [{t, zoom, fx, fy, dur, ease}]` (seconds -> frames = round(t*30)). Default if missing, derived from focus_start/end:
- f0-12 (0-0.4s): **push-in "arrival"**: zoom 1.08->1.00 out_expo (scene never starts at rest; hides cut).
- Hold 1.0 until narration references target (cue time), then **zoom-to-region**: 1.00->1.55-1.9 over **18f in_out_quart**, focus centred on region bbox. Settle with 6f overshoot 1.03x.
- Mid-scene second target: pan (no zoom change) 14f in_out_quart; or pull-back 1.0 over 16f.
- Continuous micro-drift during holds: zoom += 0.012*sin(2pi t/6) , fx += 8px*sin(2pi t/7) (smoothstep5) — keeps frame alive (no dead pixels).
- Always keep ~0.5-1.0 s between camera moves; never move during a click.
Cost: still one warpAffine on window-size cached `ui_base`. Add INTER_LINEAR only; for fast moves (|dzoom/dt|>0.6/s) blend with previous frame: `addWeighted(f, .72, prev_f, .28)` (motion-blur illusion, one extra array op, only on those ~18 frames).
Optional upscale cache: pre-resize `ui_base` to 1.9x once (INTER_CUBIC) so zoom-ins stay sharp (currently upscales blurry text at 1.24+).

## 5. Spotlight / highlight / zoom-to-region (new payload `regions: [{bbox,t,dur,label}]`)
- Precompute once: `dim_mask` = backdrop-darkening layer (frame*0.35) and cutout; per frame: `frame[y0:y1,x0:x1] = warped` then apply dim only to 4 rectangles around the region bbox (4 slice multiplies, `cv2.convertScaleAbs`) with alpha = ease(10f) 0->0.55. Cheap: tight rects only.
- Emerald rounded border around bbox (precomputed 9-slice layer, draw-on 12f) + small number badge "1/2/3" popping with out_back.
- Region hold 36-60f, release 10f. Fire at narration cue time (scene `regions[].t` aligned to cue starts from audio).
- Lower-third callout currently static at one corner: link to region (anchor next to bbox, 40px gap), slide in via spring.

## 6. Cursor realism (replace block at compositor L536-558)
- Path: cubic Bezier from c_from to c_to with control points offset perpendicular (random seeded per scene, 8-14% of distance, sign alternating), **speed profile in_out_quart**, duration = clamp(dist/1800px/s,14,30)f; **starts when narration cue begins, arrives 6f before click**.
- Overshoot-and-settle: target+ (5px along motion) at 85% then spring back over 6f.
- Hover: 5f before click, cursor scale 1.0->1.08 + target button gets 6px brightness lift (precomputed highlighted patch cropped from ui_base, alpha 8f).
- Click: cursor scale 1.0->0.88 (3f, in_out) -> 1.0 (5f out_back); 2-ring ripple (sect 2) + 1-frame white flash on target bbox (alpha .25); button gets "pressed" patch (darkened 6% patch) 4f.
- Tiny idle jitter on holds: +/-1.2px, 2 Hz, only for cursor layer.
- Fade-in: 6f out_quart at spawn, spawn at 140px offset from c_from (not t/0.25 fade at a fixed point).
- Pre-rotate/scale cursor layers once: 3 scales (1.0/0.88/1.08) cached.

## 7. Transitions (engine.py is concat-copy; do NOT re-encode globally). Implement INSIDE scene renders (cache-safe) via head/tail frames:
Add `scene["transition_in"]` rendered in first N frames of each scene (scene cache key already per-scene), and a `tail_out` of ~4f. Types:
1. **Mask wipe (default for UI->UI, 10f)**: emerald diagonal bar (precomputed 90px skewed gradient layer, 2x frame-width) sweeps L->R via out_expo; new scene revealed behind bar via column slice (`frame[:, :xb] = new`, `frame[:, xb:] = prev_last_frame`). `prev_last_frame` is cheap: render scene i-1 last frame once with same generator (idx n-1) or from cache key png (store `last.png` next to scene mp4 — 1 extra write).
2. **Match cut (UI->UI same page)**: end of scene A zooms to region (1.9x) landing on a UI element; scene B starts at zoom 1.9 on the same region and pulls back 1.9->1.0 over 18f. Needs `cam` start in B = end of A. Zero-cost.
3. **Whip push (hook->UI, bento->UI, 8f)**: outgoing content x-translate -w*0.35 with horizontal 5-tap blur (cv2.blur kernel (31,1) on cached layer, applied only 6f), incoming from +w*0.35 out_expo.
4. **Scale-through (any->CTA, 12f)**: last frame scales 1.0->1.12 with fade to backdrop (warpAffine, alpha).
5. **Dip-to-glow (chapter changes, 14f)**: backdrop emerald radial bloom; use sparingly (max 1 per video).
Rotation: hook->UI = whip; UI->UI = match cut if same screenshot else mask wipe; last UI->CTA = scale-through. Add 2f sfx "whoosh" at transition start (audio.py already has pop/chime).

## 8. Cut cadence and scene splitting (visual pattern interrupts every 2-4 s)
Keep catalog narrative; split long scenes into **beats** inside one scene render (no cache arch change; beat list in payload `beats:[{t,type}]`). Beat types: cam move, region highlight, callout swap, inset zoom-card, number count-up, cursor click, overlay pop (check/pill), backdrop pulse. **Rule: >=1 beat every 90f (3s), <=120f gap.** Hook scenes: new element every 20-30f for first 3s, then kinetic loop; cap hook to 4-5s of title (narration over UI b-roll thereafter). Hook currently 9.6s: split into hook_hero (3.5s) -> ui_spotlight b-roll with cursor (rest).
Per-video beat/cut targets (current -> target scene cuts): howto_01 7 -> 18-20; howto_02 ~7 -> 18-20; howto_03 ~7 -> 18-20; intro_01 (47s) ~6 -> 14-16; intro_02 (56s) ~7 -> 16-18. For any UI scene >6s, insert a mid-scene transition (match cut/pan to second region of same screenshot) — i.e. effective cut every 3-4s. Use alternate crops of same screenshot (different regions) as separate "virtual scenes" => cheap, no new capture.

## 9. Looping ambient motion (all templates, near-zero cost)
- Backdrop: precompute 1 wide backdrop 1.15x frame; drift via 2 numpy slice offsets: x=40*smoothstep5(sin) over 8s loop (slice, not warp). Add 2 soft emerald/cyan glow blobs (precomputed small layers) orbiting 30px, period 10s and 14s, alpha 0.12.
- 24 particles/dust dots (precomputed 1 layer, 2 sizes) scrolled up 0.4px/f with wrap (np.roll of a cached layer once per frame is cheap at layer-bbox; or use 3 offset blits).
- Chips/cards: idle float y = 3px*sin(2pi(t/3.2+i*0.2)), after entrance settle ONLY (replaces freezing `settled_canvas`; settled cache can still hold the static *base*, then blit float layers on top).
- Progress bar: eased fill + 8px glowing head; (currently linear flat). Chapter pill dot pulses 1.0->1.25 at 1 Hz.
- Light sweep over callout badge once per 4s (precomputed 60px gradient slice, 20f).

## 10. Per-template changes
**hook_hero**: kinetic headline (sect 3), chips stagger 6/5/4f with out_expo+out_back, tension element: "R 0.00"-style count-up (sect 11), 2 floating UI card thumbnails (screenshot crops) drifting behind at parallax 0.4/0.7; end with scale-through/whip. Max 4.5s.
**ui_spotlight**: arrival push, regions + dim, bezier cursor, 2-3 camera keyframes, mid-scene match-cut, callout spring and region-anchored, animated check/tick when action completes (sect 11), subtle vignette pulse on click.
**comparison_split**: cards enter from centre-split with 6f out_expo (left from -80px, right +80px), rows 5f stagger; then **winner emphasis**: loser card dims to 0.55 + scale 0.97 over 14f, winner scale 1.03 + emerald glow border pulse; red dots become animated X (draw-on 8f), green dots animated check (sect 11). VS badge pop at centre.
**workflow_bento**: cards 6/5f stagger; connecting arrows/line draw-on between cards (precomputed polyline, reveal by slice over 14f); active-step highlight travels card1->2->3 synced to narration (glow border + card lift 8px 10f); metric text counts up.
**cta_endcard**: logo spring, headline word-by-word, button1 pulse every 45f (scale 1.0->1.04, glow ring expanding), cursor glides to button and clicks at ~1.8s, URL typing/underline wipe; no freeze: loops until end.

## 11. Count-ups, progress, checkmarks (precomputed digit layers)
- Count-up: duration 24-30f, out_quart: `v=target*out_quart(p)`; render text per frame with cv2.putText on a tight bbox patch (FONT_MONO digits only) — or cache digit glyph layers 0-9 and blit; tabular alignment (fixed-width). Metrics (R 0.00 balance, 28 templates, 2 free, 22 banks).
- Checkmark: precomputed 12-step strokes (polyline progressive reveal drawn once into 12 layers); play 12f out_expo + 6f scale pop 1.0->1.15->1.0 (3 cached scales). Row strike-through for "problem" items.
- Progress: ring/bar with emerald gradient, 30f out_quart, number inside counts in sync.
- Global bottom progress bar: ease per scene boundaries, not linear.

## 12. Priority (impact / cost)
P0 (do first): (a) transitions inside scenes: mask wipe + match cut + scale-through (7); (b) beats/cadence & hook cut to <=4.5s (8); (c) camera keyframes + arrival push + zoom-to-region (4); (d) remove frozen settled hold -> idle float/ambient (9).
P1: cursor rewrite (6), region dim/highlight (5), easing library + stagger table (1,2), caption word-highlight pop.
P2: kinetic typography, count-ups/checks/progress (3,11), whip transitions, motion-blur blend.
Perf note (Athlon 3150U): all items use slices/tiny blits/one warpAffine; budget <=25 ms/frame @1280 draft. Keep scene cache key including new payload fields + `transition_in` + prev-scene signature (for last-frame dependencies) — or render transitions as *separate 10f cache entries* keyed by (prev.key,next.key) to avoid invalidating whole scenes.
