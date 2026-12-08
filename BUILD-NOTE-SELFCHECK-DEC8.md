# BUILD NOTE — SELF-CHECK + SELF-FIX (2026-12-08)

User direction: *"Bot me check krne wala bhi dalde ki sab kuch khud dekhe ekdm
sab khud gaktia dekhe error bhi thik kre bs mujhe output de best professional
shorts jaise maine kahe h refrence aur sab cheeje according."* The bot checks
its own output, finds its own mistakes, fixes errors itself, and only delivers
best professional Shorts — exactly per the locked reference styles.

## What was added

- **New module `src/bot_selfcheck.py`** (~1,100 lines): `check_video()` (locked-
  reference checklist on the rendered video), `check_voice_wav()` (voice before
  rendering), `score_topic()` + `pick_breakout_topic()` (breakout topic check),
  `check_scene_prompts()` (perfect prompts), `check_shot_pace()` (fast pace),
  `check_brand()` (brand consistency), `run_with_retries()` (self-fix driver),
  `SelfCheckError`, `RETRY_RULES`.
- **Wiring in `src/bot_part3.py`**: `mix_audio()` gained `sfx_boost` /
  `music_gain` (remix retries); `_grid_run_finish()` self-checks before the QC
  gate; `run_chat_bot()` retries each reference format once, then **FAILS LOUD
  instead of falling back to bubbles for Shorts** (bubbles is long-form only);
  `run_bot()` checks topic → prompts → voice BEFORE rendering, re-fetches
  placeholder images, re-plans slow shot plans, and does one post-mux repair
  pass (re-make music bed + re-mix + re-concat + re-mux) before failing loud.
- **`write_upload_pack()`** now starts with `CHANNEL: <display> — <tagline>`
  (Group Chat TV tagline "They talk. You watch." added to its profile).
- **§17 self-test in `run_github.py`** (27 assertions, simulated media).
- Rebuilt: `muse_bot.py` (401,991 bytes), `muse-bot-single.ipynb`,
  `muse-quality-bot.ipynb` (9 cells incl. self-check). `regen_muse_bot.py`
  splices the self-check section between Part 2 and Part 3.

## Checklist (runs on every video, before the QC gate)

Universal: dimensions 1080x1920 / 30fps, duration ≥80% requested, format is
the intended one, no placeholders, fresh visuals, voice lead-in 0.25s quiet,
voice tail audible, ending fades out, no dead air >1.5s, music low under the
voice (6–40 dB gap), SFX at key moments (punchlines/twists/reveals, not every
cut), movement everywhere (no stills), fast pace (cuts keep coming, max gap
8s), first frame hooky (colour + contrast + bright focal area), hook + debate
+ spoken-and-shown tease, caption styles (Hook/Caption/Tease, never Quote),
captions fit the frame, brand (locked style + channel caption colours + channel
name/tagline in pack), no black segments, thumbnail + pack present.

Per channel:
- **Group Chat TV**: phone chat default, grid second; ≥4 characters, distinct
  Kokoro voices; characters MOVE while talking (envelope bounce/glow/bars);
  header never overlaps; bubbles NEVER for Shorts (fail loud).
- **It Happened To Me**: photorealistic POV raw footage, two-part hook,
  "Part 1 • X.XM Views • Raw Footage" pill, bottom CAPTION, phone only where
  evidence/recording/call is relevant, handheld motion (never stills).
- **The Forgotten Version**: photorealistic dark-creepy POV, discovery,
  two-part hook, "Part 1 • [label] • X.XM Views" pill, caption, frames
  actually dark (mean luminance < 110).
- **Loss Leader**: isometric cross-section/exploded diagram, low-to-big,
  ALL text/labels/money scale/callouts baked in, fast animation (layers build,
  numbers count, callouts pop), visuals exactly depict the script.
- **What IF Only** (bot profiles): 3D comic style, Doom style, absurd hook,
  ordinary "you" as emotional centre in the first 3 seconds.
- **All 5 channels are priority** — the same bar, no channel secondary.

## Retry rules (max 2 attempts per video, then FAIL LOUD — no artifact)

| Failure | Fix attempted |
|---|---|
| Weak/obscure topic (< 40/100) | Pick strongest unused bank topic, regen script + voice |
| Generic/weak scene prompt | Regen script once, rebuild voice |
| Flat/monotone voice (pitch variance < 8 Hz) | Re-synthesize rate +8 / Kokoro speed ×1.08, re-check |
| Placeholder images | One re-fetch per scene (`regen=True`) |
| Slow shot plan | Re-plan once with tighter pace (≤2.2s) |
| Phone/grid render crash or self-check fail | Retry the other reference format once |
| Music/SFX/voice-tail/ending wrong | Re-make music bed + re-mix (boosted SFX if needed) + re-concat + re-mux |
| Anything still failing | **FAIL LOUD** — no artifact, log names the exact failed items |

## Speed budget (self-check must be FAST on the GitHub CPU runner)

Checks are cheap: one audio decode (8 kHz mono), ~10 small frame grabs
(160x90), one ffmpeg scene-detection call, text reads. No CLIP scoring on
every frame, no full re-render in the check. Measured: ~5–10s for a 30s Short
(standalone §17: a 3s test video checks in well under 30s including builds).

## Honest limits (what the bot CANNOT detect)

- It cannot judge whether a joke is funny, whether a voice mumbles or
  mispronounces, or whether an image truly matches the reference style —
  those still need the user's eyes.
- **Kokoro is a good TTS but it IS a synthetic voice.** It cannot fully match
  a human voice actor (MAI_03/Chip). The bot maximises expressiveness (speed,
  pitch, emphasis, pauses, pitch-variance check + retry) but cannot make it
  100% human.
- **The bot cannot guarantee views/virality.** It can only maximise the
  ingredients: breakout topic (familiar + shocking + relatable), absurd hook,
  retention (movement, pace, re-hooks), debate, tease.
- It cannot verify factual truth (Loss Leader numbers must still come from
  SEC filings/reports/reputable press at script time).
- Pixel checks are heuristics (frame diffs, luminance, colour presence) —
  a video can pass every check and still look off-brand to a human.

## Self-test result (§17, standalone run 2026-12-08 ~18:45 IST)

**ALL PASS — 27 assertions, exit 0, ~66s.** Good professional Short passes
every check; bubbles fallback fails `format-is-intended`; silent ending fails
`voice-tail-or-endcard`; placeholder fails `no-placeholders`; Quote caption
fails `caption-styles`; frozen video fails `movement`; expressive voice passes,
flat voice fails `voice-expressive`; retry driver self-fixes on attempt 2 and
raises `SelfCheckError` on permanent failure; strong topic 100/100 passes,
weak topic 10/100 fails, bank pick returns a strong unused topic; pro prompts
pass, generic prompt fails; fast shot plan passes, lingering plan fails; brand
passes, wrong colours / pack without channel name fail; wiring strings present
in part3 + `muse_bot.py`.

## NOT proven (follow-ups)

- **Full `run_github.py --self-test` was NOT completed end-to-end in one run.**
  A run on 2026-12-08 ~18:35 IST passed everything up to §14's string checks
  and was then killed mid-§14 functional test (runtime timeout, exit 120 —
  not a test failure). The §17 standalone run above proves the self-check
  module itself. Re-run the full self-test once before pushing.
- **Nothing is live-proven.** No GitHub run has used the self-check yet.
  Next: push, then live-test one Short per channel, one by one (Phone Chat
  first — quota-immune).
- Image channels still depend on Gradio quota (exhausted 2026-12-08) or a new
  source (Cloudflare not set up). The self-check will fail those runs loud
  instead of shipping placeholders — which is the point, but it does not
  create images.
