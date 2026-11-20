# TaxClean Videos: Script + Sound Direction
Scope: copy and audio only, no code edited. Sources: `catalog.py`, `audio.py`, measured `intro_01` and `howto_02` MP4s.

## 1. Audit findings
**Measured:** `intro_01` has -16.8 LUFS integrated, LRA 3.7, true peak -3.2 dBFS. `howto_02` has about -17.2 LUFS. Both are 2.5 to 3 LU under the -14 target, so YouTube will turn them *up*. The measurements say nothing bad about dynamics. The mix is simply timid.
Raw scripts run 124 to 162 words. At 140-150 wpm that is 50 to 65s. The rendered videos run longer because each scene adds lead-in/tail padding and the 6-scene how-tos hit 160+ words.

**Copy problems**
- Hooks name the pain but with no number or stake. "Still spending Sunday nights..." is decent. The other four are throat-clearing: "Every time you upload...", "In the next sixty seconds...", "Preparing a bi-monthly...", "Tired of clients emailing...".
- Sentences are 25 to 37 words. A VO line over about 20 words needs a breath that TTS will not take. `howto_02` scene 2 lists 5 boxes in one breath.
- Jargon read aloud badly: "browser RAM", "EOF revision markers", "Producer metadata", "3-stage privacy engine", "optical character recognition". Replace with plain outcomes.
- Filler and UI narration ("Click X, then Y") that the screen already shows. VO should give the *why*; the UI shows the *how*.
- **Claim risks.** Check each against `website/index.html` before shipping:
  - "ready in ten seconds" / "IN 10 SECS": not found on the site, so remove it.
  - "mathematically balanced" / "Mathematical proof": soften to "balances to R 0.00 or tells you why".
  - "tamper detection": say "flags signs of editing", never "proves fraud".
  - "complete offline": supported only for digital PDFs, with the site's Airplane Mode note. Always qualify it.
  - Free tier is exactly **2 statements, up to 5 pages each**. Scripts say "two free statements" and never imply unlimited.
  - "No sign-up" is supported by the site trust line ("No sign-up · 2 free conversions"). Prices confirmed: R 49 single, R 100 7-day pass, R 249/mo Pro, R 850/mo Practice (5 seats).
  - Keep Section 72 and "POPIA compliant" out of VO. Say "built so statements never leave your browser". Never claim legal compliance on behalf of the user.
- Brand: no em-dashes. `catalog.py` narration uses them (intro_01 s5, intro_02 s4, howto_03 s4). TTS also stumbles on them. Use periods. Never mention a desktop app or the Microsoft Store.
- "Zero-upload" and "no cloud" are claims about processing. For the optional AI stage, say "unless you choose AI help".

**Voice and prosody**
- `en-ZA-Luke/Leah` are standard-tier neural voices and sound flat and slightly synthetic. Switching voices mid-series (Luke, Leah, Luke, Luke, Leah) weakens brand identity.
- Recommend **`en-US-AndrewMultilingualNeural`** (warm, authoritative) for every video, with `en-US-AvaMultilingualNeural` as the alternate for the practice/client-link video only if you want a female counterpart. Keep one voice per series. If SA accent matters more than polish, keep `en-ZA-LukeNeural` for everything, but prefer Andrew.
- `rate="+7%"` on top of an already brisk voice causes rushed endings. Use `rate="+0%"` to `+4%` with shorter sentences, `pitch="-2Hz"` on Andrew for gravitas, and `volume="+0%"` (level is handled in the chain).
- edge-tts exposes only rate/pitch/volume. It does not pass SSML styles or `<break>`. Get pauses from punctuation. Better still, split each scene into sentence chunks and join them with generated silence. Use 280ms after a period, 450ms after the hook, 120ms between clauses. This needs a code change in `synthesize_voiceover_cached`, to be done by whoever owns the code.
- TTS-only respellings (keep the original text for captions): `Xero` as `Zee-roh`, `SARS` as `Sars`, `VAT201` as `VAT two-oh-one`, `R 0.00` as `zero rand`, `Pastel` as `Pas-tel`, `taxcleanza.com` as `tax clean zah dot com`.
- `lead_in_s` 0.25 and `tail_pad_s` 0.45 are fine. Per-scene RMS normalising (`target_rms=0.20`, gain cap 3.2) makes scene-to-scene VO level jump. Fix by normalising once per video, or by loudnorm per clip (see §3).

**Music bed (`ensure_sfx_library`)**
- Sine-only additive pad with no filter, no attack shape and no envelope movement sounds like a test tone, "hold-music for a bank".
- Chord changes are 6s crossfades, so they land at arbitrary points relative to scene cuts.
- `bed_offset_s` restarts the loop each scene, which risks audible chord jumps at scene boundaries.
- The 73 Hz muted pulse is the only rhythm and has no kick, hat or swell, so it has no energy.
- A fixed 0.58 duck at 25ms blocks makes the bed pump. SFX are fine but sparse: only 3 whoosh/pop events per video and no transition whooshes.
- Duck is computed from VO peak, not RMS, and the bed gain is a fixed 0.11.

## 2. Rewritten scripts
Target: 105-125 spoken words, 45-60s of VO at ~145 wpm, plus visual breathing room. No em-dashes. Style: short lines, concrete numbers, one idea per scene.
`[BEAT]` is the on-screen action. `[SFX]` gives the cue in seconds from scene start.

### V1 `intro_01_channel_trailer` (~52s, 117 words)
1. **HOOK** `[BEAT: stacked bank PDFs, cursor typing; red "1 wrong digit" chip]` [SFX: soft tick on each keystroke, 0.0-1.2; low riser 1.6-2.8]
   > "It's Sunday night. You're retyping a bank statement into Excel. One wrong digit, and the whole month doesn't balance."
2. **PROMISE** `[BEAT: logo reveal, PDF dropped into taxcleanza.com]` [SFX: whoosh in at 0.0, chime on drop at 1.2]
   > "TaxClean turns that PDF into a clean spreadsheet. In your browser. The statement stays on your machine."
3. **PROOF 1** `[BEAT: ledger zoom, green "Balanced R 0.00" card]` [SFX: tick on card pop 1.6]
   > "Every line is checked against the running balance. It matches to zero rand, or it tells you where it doesn't."
4. **PROOF 2** `[BEAT: bento, exports then VAT201 then PoP]` [SFX: pops at 0.4/1.0/1.6]
   > "Then export to Excel, Xero, Sage Pastel or QuickBooks. Build your VAT201 working paper. Check up to fifty payment slips at once."
5. **CTA** `[BEAT: end card "2 free statements", url]` [SFX: chime 0.3, bed swells and resolves]
   > "Your first two statements are free. Try it at taxcleanza.com."

### V2 `intro_02_popia_zero_upload` (~50s, 112 words)
1. **HOOK** `[BEAT: PDF flying across a world map toward a server; red "Offshore" chip]` [SFX: riser, then low thud at the server]
   > "That bank statement you just uploaded. Where did it go? Account numbers, salaries, supplier payments. Sitting on a server you've never seen."
2. **CONTRAST** `[BEAT: comparison split: cloud tool vs TaxClean]` [SFX: whoosh 0.0; pop 0.7; chime 2.2]
   > "TaxClean works differently. It reads the statement inside your browser, on your own computer, so the PDF never leaves it."
3. **PROOF** `[BEAT: "How It Works" modal; Wi-Fi icon off]` [SFX: tick on click 1.8]
   > "Don't take our word for it. Open the page, switch to Airplane Mode, and convert a digital PDF. It still works. Scanned pages use on-device reading too, and AI help is optional."
4. **PRICE** `[BEAT: pricing modal, R 100 pass highlighted]` [SFX: pop per plan]
   > "Two free statements to start. Then a seven-day pass for one hundred rand, or monthly plans for firms. No lock-in."
5. **CTA** `[BEAT: end card]` [SFX: chime]
   > "Keep client statements private. Start at taxcleanza.com."

*Verify "no lock-in" and the 7-day pass price against the site before render (R 100 7-day pass confirmed).*

### V3 `howto_01_pdf_to_excel_xero_pastel` (~55s, 123 words)
1. **HOOK** `[BEAT: finished ledger with "Balanced R 0.00", timer overlay "0:55"]` [SFX: tick, riser]
   > "Here's how to turn any bank PDF into a balanced import file for Excel, Xero or Pastel. Start to finish, in about a minute."
2. **STEP 1** `[BEAT: output picker, then file drop]` [SFX: whoosh in, click on pick 1.2, pop on drop 2.4]
   > "Go to taxcleanza.com. Pick your output, like Xero or Sage Pastel. Then drop in your statement. You can add several months at once. Locked PDFs and scans work too."
3. **STEP 2** `[BEAT: reconciliation card; GL toggle]` [SFX: chime on green card]
   > "Check the green card. 'Balanced, zero rand' means no missing rows. Turn on GL codes if your accounting software needs them."
4. **STEP 3** `[BEAT: Add Category dialog, rules list]` [SFX: ticks per field]
   > "Add a custom category once. Set the VAT rate and a vendor keyword, and next month's statement sorts itself."
5. **STEP 4** `[BEAT: export menu scroll]` [SFX: whoosh then pop]
   > "Download the file. Excel, Xero, Pastel, QuickBooks and more, with the exact column layout each one expects."
6. **CTA** `[BEAT: end card]` [SFX: chime]
   > "Try it on your own statement. Two are free at taxcleanza.com."

### V4 `howto_02_sars_vat201_and_forensic_audit` (~58s, 130 words)
1. **HOOK** `[BEAT: SARS VAT201 form, eFiling clock, stack of PoPs]` [SFX: riser]
   > "VAT201 is due, and your working paper is a pile of statements. Here's how to build it, and check your proofs of payment, in under two minutes."
2. **STEP 1** `[BEAT: ledger with VAT tags; Engen row 0%]` [SFX: ticks on tag pops]
   > "Load a statement. TaxClean tags standard-rated items at fifteen percent, marks fuel as zero-rated, and leaves out SARS payments and internal transfers."
3. **STEP 2** `[BEAT: VAT201 tab, boxes highlight in sequence]` [SFX: tick per box]
   > "Open the VAT201 tab. Output tax, input tax, zero-rated totals and net VAT are laid out like the return. Download the Excel schedule for your file."
4. **STEP 3** `[BEAT: Forensic tab; PoP batch drop]` [SFX: whoosh, scan beep, chime on match]
   > "Switch to the Forensic tab. It flags signs a PDF was edited. Drop in up to fifty proofs of payment and it matches them to the statement."
5. **BONUS** `[BEAT: Affordability tab, bounced debit chips]` [SFX: pop]
   > "Assessing a loan or lease? The three-month view shows monthly surplus and flags bounced debit orders."
6. **CTA** `[BEAT: end card]` [SFX: chime]
   > "Build your first VAT201 summary free at taxcleanza.com. Review before you file."

*Add "Review before you file" in VO and caption: working paper, not tax advice. "Forensic" is a screening aid, not proof of fraud.*

### V5 `howto_03_practice_client_link` (~52s, 118 words)
1. **HOOK** `[BEAT: phone with blurry statement photo, inbox full of "statement.pdf (2)"]` [SFX: notification pings stacking, then cut to silence]
   > "Chasing clients for bank statements, and getting a blurry photo instead? Give them a link with your firm's name on it."
2. **STEP 1** `[BEAT: Client Link nav click, type firm name, banner appears]` [SFX: click, typing ticks, chime when link appears]
   > "Click Client Link. Type your firm's name. TaxClean builds a link with your practice banner on it."
3. **STEP 2** `[BEAT: Share via WhatsApp / Email buttons]` [SFX: whoosh as message sends]
   > "Send it by WhatsApp or email. Your client needs no app and no password."
4. **STEP 3** `[BEAT: client view: drop file, green Balanced card, download]` [SFX: pop, chime on balanced]
   > "They open the link, drop in their statement, and see it balance. The PDF is read in their browser, not uploaded to us. Then they send you a clean Pastel, Xero or Excel file."
5. **PLAN** `[BEAT: Practice plan card R 850, 5 seats]` [SFX: pop]
   > "The Practice plan is eight hundred and fifty rand a month. Five seats, unlimited statements, your branding."
6. **CTA** `[BEAT: end card]` [SFX: chime]
   > "See the client link at taxcleanza.com."

## 3. Audio chain spec
Target for the final mux: **-14 LUFS integrated, -1.0 dBTP, LRA about 5-7.** Build at 48 kHz float, finalise last.

**A. VO chain (per scene WAV, before mixing).** Normalise nothing in numpy. Run this:
```
ffmpeg -i vo_raw.wav -af "highpass=f=85,lowpass=f=14000,\
equalizer=f=220:t=q:w=1.0:g=-2,equalizer=f=3200:t=q:w=1.2:g=2.5,equalizer=f=10000:t=h:w=4000:g=1.5,\
adeclick,deesser=i=0.45:m=0.5:f=0.5,\
acompressor=threshold=-20dB:ratio=3:attack=8:release=140:makeup=4:knee=4,\
aecho=0.8:0.9:42:0.07,\
alimiter=limit=0.89:attack=3:release=40" vo_fx.wav
```
- `aecho` at 42 ms and 0.07 gives a short room tail. Do not exceed 0.1. Skip it if the voice already sounds roomy.
- If loudnorm per clip is wanted, add `loudnorm=I=-16:TP=-2:LRA=7` at the end of the VO chain only, so every scene sits at the same VO level. Then set the bed relative to it.
- Pause generation: concatenate sentence chunks with `anullsrc=r=48000:cl=stereo` at 0.28s, or `adelay` per chunk.

**B. Music (replace the procedural bed).** Render **one 64s continuous track per video**, not 24s loops with per-scene restart. Pass the whole track to the final mix and trim it to the video length; end on the tonic and fade 1.5s.
- **Tempo/key:** 96 BPM, 4/4 (bar = 2.5s), key of **A minor to C major** (hopeful), 8-bar loop of **Am9 - Fmaj7 - Cmaj7(add9) - G6/9**, 2 bars each.
- **Pad (lowpass, slow):** 3 detuned saws per note (±7 cents), `lowpass=f=1800`, attack 1.2s, release 1.5s. Voicing: root + 5th + 9th + 3rd. Keep notes in 110-660 Hz.
- **Sub/bass:** sine on the root, one 1.2s note per chord, 55-98 Hz, soft sine, level -22 dB below the pad.
- **Pluck arp:** 8th notes (0.3125s), sine+triangle, 2 octaves up, 40 ms decay, 25% velocity random, stereo ping-pong at 0.375s. Gain -26 dBFS. Enters at bar 3 (after the hook), drops out in the last bar before the CTA.
- **Pulse:** soft kick (sine 55 Hz, pitch drop 120 to 50 Hz, 90 ms) on beats 1 and 3 from bar 3. Closed hat (highpassed noise, 30 ms, -32 dBFS) on off-beats, bar 5 onward. No percussion in the hook (bars 1-2) so the VO leads.
- **Risers:** 1.5s filtered-noise swell (`highpass` sweep 400 to 6000 Hz, gain ramp 0 to -18 dBFS) ending 0.15s *before* each scene cut. Tail of 0.3s reverb. Place them from the scene-duration list, not by guess.
- **CTA lift:** at the CTA scene, open the filter to 3.5 kHz, add a root-octave swell, and resolve on C major with a final bell (1318 Hz, 1.4s decay).
- **Master bus for music:** `highpass=f=40,equalizer=f=300:t=q:w=1:g=-2,alimiter=limit=0.7`. Final music level: **-24 LUFS short-term under VO, -20 LUFS in gaps**.

**C. Sidechain (ffmpeg, replaces the numpy duck).** `[vo]` is the dry VO, `[mus]` is music:
```
[vo]asplit=2[vo_a][vo_sc];
[mus][vo_sc]sidechaincompress=threshold=0.035:ratio=6:attack=25:release=450:makeup=1:level_sc=1[ducked];
[ducked]volume=-3dB[bed]
```
Threshold of 0.035 on a -20 dB VO duck gives about -7 to -9 dB under speech. 450 ms release lets the music breathe back between sentences, so no pumping.

**D. SFX design.**

| Event | Spec | Level vs VO peak |
|---|---|---|
| Transition whoosh | 0.45s, pink noise, bandpass sweep 300 to 5000 Hz, attack 120ms, lands on the cut | -18 dB |
| UI tick | 1650 Hz sine, 35 ms, exp decay 90/s, no 420 Hz body | -24 dB |
| Pop (card) | sine 520 to 1000 Hz sweep, 80 ms | -22 dB |
| Success chime | Cmaj9 bell (E5, G5, B5, D6), 0.7s decay | -20 dB |
| Riser | see music | -20 dB |
- Pan taps +/-10% randomly. High-pass all SFX at 150 Hz. Do not let SFX fire during a stressed word, so shift ±0.15s onto pauses.
- **Final mix:** `[vo_fx]` at 0 dB, `[bed]` per C, SFX `volume=-6dB`.

**E. Master and delivery (per video, after concat).** Two-pass loudnorm:
```
# pass 1: measure
ffmpeg -i mix.wav -af loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json -f null -
# pass 2: apply measured_* values
ffmpeg -i mix.wav -af "loudnorm=I=-14:TP=-1.0:LRA=7:measured_I=..:measured_TP=..:measured_LRA=..:measured_thresh=..:offset=..:linear=true,alimiter=limit=0.89:level=false" \
  -ar 48000 -c:a aac -b:a 256k out_audio.m4a
```
Acceptance checks, run on the final MP4 with `ffmpeg -af ebur128=peak=true -f null -`:
- I between -14.5 and -13.5 LUFS, true peak at or below -1.0 dBTP.
- Max 0.8s of digital silence at any point, and none from 0 to 2s.
- VO-to-bed ratio of at least 14 LU in speech sections.
- Scene-to-scene VO difference at most 1.5 LU.
- No chord discontinuity at scene boundaries (continuous track, no loop restarts).

## 4. Priority order
1. Fix claims and copy first: remove "ten seconds", drop em-dashes, soften forensic and offline claims. These are legal and brand risks.
2. Voice: switch the whole series to Andrew Multilingual with chunked pauses and `rate +0..4%`.
3. Loudness: normalise the mix to -14 LUFS, per video.
4. Music: replace the sine pad with the continuous 96 BPM track, with risers and a proper sidechain.
5. SFX polish: transition whooshes and quieter UI ticks.
