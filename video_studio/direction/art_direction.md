# TaxClean Art Direction Audit and Spec (1920x1080 unless noted)
Evidence: frames in `video_studio/.cache/qa_art/`, thumbnails reviewed, `compositor.py` read in full.

## 1. Brutal diagnosis
1. **The screenshot is the whole video and it is unreadable.** `ui_spotlight` fits a 1920x1080 full-page capture into an ~1750x900 window. Table text is about 9-11 px, so at 1080p on a phone it is mush. Premium launch videos show one cropped region at 1.6-2.4x, never the whole page.
2. **The screenshot is a pale mint page on a near-black canvas.** It glares and looks pasted on. A 3 px grey border is the only framing. There is no browser chrome, no shadow, no rounded corners, no perspective or depth.
3. **The callout card sits on top of the UI it explains.** In v1 it hides the Balance and Amount columns. In v2 it covers the left table. In v3 it hides the "Practice & Firm" price card. The cursor covers the number it points at ("Balanced (R 0.00)"). Cards and captions overlap in the bottom 250 px.
4. **The caption is a rounded black pill with a grey border.** It reads as an editor default, not a designed lower third. Cues are also fragments ("into Excel by hand?", "client link — or embed the"). Cue chunks must be whole phrases.
5. **Typography has no system.** It is all Segoe UI Bold at near-equal weights, with default tracking and 74 px headlines in a 1920 canvas. A hero headline should be 120-140 px, with -2% tracking and a 1.05 line height. The subline is grey on near-black at 31 px and wraps to an orphan ("browser."). `hook_hero` leaves 40% of the frame empty with 3 small chips floating in space.
6. **Colour is one flat navy gradient plus a visible 32 px grid.** The emerald and cyan glows are only about 13% alpha, so the grid reads as graph paper. There is no accent hierarchy. Emerald is used for everything: pills, borders, headline, buttons, progress.
7. **Depth is missing.** Cards use alpha fills and 2-3 px coloured outlines. They have no drop shadow, inner highlight, glass blur or gradient border. Glow-outline cards read as 2015 "dark dashboard".
8. **The logo is a 50 px chip in the corner,** and the progress bar is emerald with the channel/chapter pill beside it. That is fine as chrome but too small to build brand. The end card logo (170 px) is the only brand moment.
9. **The thumbnails are close but not clicking.**
   - Headline is Segoe Bold at 72 px, in 3 lines and about 8 words. Target is 3 words at 150+ px.
   - The UI card is a tiny, unreadable screenshot (the same full-page mush).
   - Amber bar at the bottom competes with the headline. The kicker pill is noise.
   - There is no arrow, circle or before/after tension.
   - White and emerald/cyan on navy has medium contrast, not "pop" contrast.

## 2. Global design system (implement in constants first)
**Fonts (all verified installed in C:/Windows/Fonts):**
| Role | File | Notes |
|---|---|---|
| Display | `seguibl.ttf` (Segoe UI Black) | Headlines/thumbnail only, 100-140 px |
| Title | `segoeuib.ttf` | 40-56 px |
| UI label | `seguisb.ttf` | Semibold, 22-30 px |
| Body | `segoeui.ttf` / `segoeuisl.ttf` | 28-34 px |
| Mono | `consolab.ttf` | numbers and shortcuts only |

Inter and Segoe UI Variable are NOT installed. Do not depend on them; optionally bundle `Inter-*.ttf` into `assets/fonts` later.

**Tracking.** Pillow has no tracking. Add `_draw_text_tracked(draw, xy, text, font, fill, tracking_em)` that draws per-glyph using `font.getlength` plus `tracking_em*size`.
- Headlines: -0.02 em.
- ALL-CAPS labels: +0.12 em.
- Body: 0.

**Type scale (1920 canvas):**
| Token | Size | Font | Line height |
|---|---|---|---|
| H1 | 128 | Black | 1.05 |
| H2 | 64 | Bold | 1.15 |
| H3 | 40 | Semibold | 1.2 |
| Body | 32 | Regular | 1.4 |
| Label | 22 | Semibold caps, +0.12 em | |
| Caption | 38 | Semibold | |

Never use anything below 22 px.

**Colours:**
| Token | Hex |
|---|---|
| `BG0` | `#05080F` |
| `BG1` | `#0B1220` |
| `SURFACE` | `#101A2E` |
| `SURFACE_HI` | `#16233D` |
| `HAIRLINE` | `rgba(255,255,255,0.10)` |
| `TEXT` | `#F8FAFC` |
| `TEXT_2` | `#A8B5CA` (min 7:1 on BG0; replaces the 94A3B8 muted grey) |
| `BRAND` (single hero accent) | `#10B981` |
| `BRAND_HI` | `#34D399` |
| `INFO` | `#38BDF8` (use sparingly: links/URL only) |
| `WARN` | `#FBBF24` (thumbnail only) |
| `BAD` | `#F87171` |

Rule: **one accent per frame.** Emerald is the hero. Cyan is only for URLs. Amber is only for thumbnail callouts.

**Backdrop (`_make_backdrop`):**
- Remove the 32 px grid. Replace it with a dot grid: 2 px dots, 48 px pitch, `rgba(255,255,255,0.045)`, masked by a radial vignette so the dots fade toward the edges.
- Vertical gradient `#05080F` to `#0B1220`.
- Glow 1: ellipse centred (1500, 250), 900x700, `#10B981` at alpha 38, blur 160.
- Glow 2: centred (300, 950), 800x600, `#2563EB` at alpha 30, blur 180.
- Add ±1.5% noise grain (sigma 3 on uint8) to kill banding, which is visible in the dark gradients after h264.
- Final vignette: multiply by 0.85 at the corners.

**Elevation recipe (cards):**
1. Shadow: draw the rounded rect in black alpha 150, offset (0, 28), blur 48. Second contact shadow: alpha 90, offset (0, 6), blur 12.
2. Fill: vertical gradient `#16233D` to `#101A2E` at alpha 235.
3. Gradient border, 2 px: top-left `rgba(255,255,255,0.28)` fading to `rgba(255,255,255,0.06)` bottom-right. Do NOT use a saturated coloured outline. Accent goes in a 6 px top-left dot or a 3 px top edge highlight only.
4. Inner highlight: 1 px line `rgba(255,255,255,0.12)` at y=1 inside the top edge.
- Radii: cards 28, pills full, buttons 20, browser window 20.
- Safe margins: 120 px left/right, 72 px top, 96 px bottom. Layout grid: 12 columns, 80 px gutter, 1680 px content width.

## 3. Device framing and screenshot legibility (highest priority)
**`_render_browser_frame(content_bgr, w, h, url)` returns an RGBA layer:**
- Window 1560x900 centred at x=180, y=96. Radius 20, same elevation recipe, plus emerald glow alpha 40, blur 120 behind it.
- Chrome bar is 56 px tall, `#1B2436`, with a 1 px bottom hairline `#2B3750`.
  - Traffic dots at x+28, y+28: r=7, spaced 24 px, colours `#FF5F57` `#FEBC2E` `#28C840`.
  - URL pill: 720x32, centred, `#0F1626`, radius 16, lock icon, text `taxcleanza.com` in Segoe UI semibold 18 px, `TEXT_2`.
- The content area is 1560x844, clipped to the bottom radius.
- Because the screenshot is light, add a 12% `#05080F` overlay gradient on the outer 60 px of the content so it sits inside the dark scene. Optional: 0.96 gain on content brightness.

**Crop-zoom, not full-page.** Replace `zoom_start/zoom_end` 1.0-1.24 with explicit `region` rects in source px, e.g. `region: [x,y,w,h]` (aspect 1560:844).
- Every ui_spotlight scene shows ONE region, 700-900 px wide in source. This gives 1.7-2.2x magnification, so table text lands at about 22-26 px.
- Camera: ease_in_out from the full-page region to the target region over 0.9 s (a "zoom-in reveal"), then a slow 3% push.
- Add a focus treatment: dim everything outside a rounded highlight rect (target rect + 16 px) to 55% brightness, with a 3 px `BRAND` outline, radius 14, and a soft glow.
- Source screenshots must be captured at 2x DPR (3840 wide) so the zoomed crops stay sharp. Never upscale a 1920 capture beyond 1.25x.

**Callout (replaces `_render_callout_layer`):**
- Width 460, placed OUTSIDE the browser frame whenever possible. Shrink the window to 1280x760 at x=100 and put the callout card in the right rail at x=1440-1800, y=300. Fall back to the lower-left only when the focus rect is not there.
- Never overlap the focus rect. Compute rect intersection and flip the side.
- Content: label 20 px caps `BRAND_HI` with a 10 px dot, title 40 px Bold (max 2 lines), body 26 px `TEXT_2`, optional keycap.
- Keycap: 8 radius, `#0B1220`, bottom border 3 px `#2B3750`, text consolab 22 px.
- Connector: 2 px line with a 10 px dot from the card edge to the focus rect (`BRAND`, alpha 200).
- Cursor: draw at 100%, but offset so the tip is on the edge of the target, never on its text.

## 4. Lower-third caption
- Drop the black pill. Use a frosted bar:
  - Position: x=120..1800 max, bottom y=1080-96-84=900..984 (bar height 84, radius 22).
  - Fill `rgba(5,8,15,0.72)` plus a backdrop blur of the frame beneath (Gaussian r=24 on the ROI).
  - 1.5 px top hairline `rgba(255,255,255,0.14)`.
  - Text 38 px Semibold `TEXT`, centred, tracking 0. Highlight the key word in `BRAND_HI`.
  - Max 2 lines, max 62 characters per cue. Merge cue fragments into phrases of at least 1.5 s.
- Fade and rise 12 px over 0.18 s.
- Move the logo/chapter chrome to y=48 and drop the progress bar to 3 px with the `BRAND_HI` to `BRAND` gradient. Keep all content above y=900 so captions never collide.

## 5. Per-template redesign
**hook_hero** (kill the empty centre):
- Left-aligned, 120 px margin. Kicker label at y=250 (22 px caps, +0.12 em, `BRAND_HI`, 40 px line to its left).
- H1 128 px Segoe UI Black, 2 lines max, 3-5 words per line, x=120, y=300, line height 1.05. The second line has a `BRAND_HI` to `INFO` horizontal gradient fill (mask text, gradient 90 deg).
- Subline 36 px Light, `TEXT_2`, max width 900, y after H1 + 40 px. Must never leave a single orphan word.
- Right half (x=1080-1800): hero visual in a browser frame at 1.15x, rotated 6 deg about the Y axis (fake perspective using `cv2.warpPerspective`, left edge 4% taller), with a soft emerald glow. Float animation ±8 px sin(t*1.2).
- Chips: move to the bottom-left at y=860 as a single row, 22 px, no coloured fill (hairline outline only).

**ui_spotlight**: see §3. Window 1280x760 at (100,150); right rail callout. Step badge becomes a big numeral "02" at 96 px Black, `rgba(255,255,255,0.12)`, top-left of the rail, above the label.

**comparison_split**:
- Title 64 px Bold at y=96. Two cards 780x600 at x=120 and x=1020, y=240, gap 120. Between them sit a 72 px circular "VS" badge (`SURFACE_HI`, hairline).
- Left card is muted: desaturated, 0.8 opacity, `BAD` icon (x) rows. Right card is lifted: 1.03 scale, `BRAND` top-edge 3 px highlight, glow alpha 45, `BRAND_HI` check icons.
- Draw real vector icons (check/x, 28 px) instead of dots. Row text 30 px Semibold, row height 88, 3-4 rows only.
- Add a hero number on the winner card ("R 0 uploaded", 72 px Black, `BRAND_HI`).

**workflow_bento**:
- Title 64 px Bold left-aligned at x=120, y=96. Subtitle 30 px `TEXT_2`.
- Bento grid on 12 columns: card A 820x560 (large, with a cropped UI region inside a mini browser frame), cards B and C 380x560 stacked or 2x 380x270. Card gap 32, radius 28.
- Step numbers "01 02 03" 22 px caps `BRAND_HI`, no pill. Card title 40 px Bold, body 26 px.
- Connect cards with a 2 px dashed `BRAND` line and a travelling 10 px dot.
- Metric uses consolab 56 px, no inner box.

**cta_endcard**:
- Centred. Logo 220 px with a 40 px emerald glow, y=140.
- H1 96 px Black, y=400: "Try it free in your browser."
- Subline 34 px `TEXT_2`: "2 free statements. No sign-up. 100% on-device."
- One primary button 640x112, radius 56, `BRAND` to `#059669` gradient, text `#04110C` 38 px Bold, shadow glow alpha 90, blur 40, y=620. Second line below: `taxcleanza.com` in 44 px Semibold `INFO` at y=790 (URL as text, not a second competing button).
- Add a 1.5 s slow scale 1.00 to 1.03 and a subtle shine sweep across the button.
- Keep the end-screen safe zones: leave the right 480x270 at x=1400-1880, y=660-930 empty for YouTube end-card elements.

## 6. Thumbnails (1280x720, regenerate all 5)
- Layout: headline at the left, 3 words max, stacked on 3 lines. Segoe UI Black 190 px, tracking -0.03 em, line height 0.92, x=56, y=90. Fill white `#FFFFFF` with 8 px black stroke + 14 px blur drop shadow. Key word in `#34D399`; allow one word in `WARN #FBBF24`.
  - Example: "PDF → EXCEL", "VAT201 IN SECONDS", "ZERO UPLOAD" (shortened to fit).
- Remove the kicker pill and the amber bar. Use one small amber sticker, rotated -4 deg: "60 SEC" or "FREE", 56 px Black, at the bottom-left or top-right.
- Right 55%: a **cropped, zoomed UI region** (e.g. the Reconciliation cards or the format picker) in a browser frame, 640x520 at (600,100), tilted 4 deg, with a green glow. Text in the crop must be at least 28 px at 1280 wide.
- Add one callout: a hand-drawn-style red/amber arrow (8 px, round caps) or a circle around the key number ("R 0.00") plus a before/after element: a messy PDF icon, then an arrow to a clean Excel icon.
- Background: radial glow `#10B981` alpha 90 behind the UI on a solid `#05080F`. No grid.
- Contrast check: headline luminance vs background must be at least 12:1. Verify legibility at 168x94 (downscale test in the QA script).
- Logo: 72 px in the top-right, with no pill.

## 7. Implementation order
1. Constants, fonts, `_draw_text_tracked`, gradient/shadow helpers (`_shadow_rrect`, `_gradient_border`).
2. New backdrop (dot grid, glows, grain, vignette).
3. `_render_browser_frame` + region crop + focus dim + callout placement without overlap, plus the new lower third. These fix the biggest legibility problems and affect all three how-to videos.
4. Recapture screenshots at 2x DPR with specific regions.
5. `hook_hero`, `cta_endcard`, then `comparison_split`, `workflow_bento`.
6. Thumbnails, then a QA script that downscales each to 168x94 and verifies that the headline is legible.
- Constraints: web-only product, so never mention desktop/Microsoft Store; the copy "Chrome, Edge & Safari" is fine.
