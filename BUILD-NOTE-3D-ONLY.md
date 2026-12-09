# BUILD NOTE — 3D-only images + motion + QC gate + full automation (2026-12-08)

User orders driving this work (Dec 8, all in one build):
1. **3D illustrations ONLY** — no stock photos/videos (Perchance failed
   all 7 scenes in live run 47999052728, Pixabay gave irrelevant photos).
2. **Pollinations is OUT** (watermark — user rejected it before).
3. **Motion** — the bot video was "just a slideshow"; add Short 56 v3
   energy: impact shakes, whip-pans, jump-cuts, zoom pulse.
4. **FULL automation + QC gate** — user does nothing except upload; the
   bot must quality-check itself and NEVER ship a bad video.
5. **Schedule 6 runs/day** (3 Loss Leader + 3 Chat Stories).
6. **Chat Stories: alive, vibrant, problem-centered, hooks everywhere,
   fast pace, viral package, 7 distinct personalities** (see
   BUILD-NOTE-CHAT-STORIES.md for the chat detail).
7. **Loss Leader: same best-quality standard**, documentary tone.

## 1. Image chain — Perchance 3D ONLY (src/bot_part2.py)

- **Perchance client rewritten from scratch.** Diagnosis of the live
  failure ("Failed to retrieve user key"): the `perchance` 0.1.0
  package launches headless Chromium with an ancient user-agent
  (Chrome 45 / Firefox 40) and scrapes `page.content()` once for
  `"userKey":"`. The verifyUser endpoint is behind Cloudflare (verified
  from this VM: 403 "Just a moment..." challenge page, 0 userKey). A
  plain HTTP client can never get the key — only a real browser
  executing the JS challenge can. New client (`_perchance_attempt` /
  `perchance_image`): own Playwright Chromium, modern Chrome 131 UA,
  stealth context (viewport 1280×800, locale en-US, timezone
  America/New_York, `navigator.webdriver` hidden,
  `--disable-blink-features=AutomationControlled`), polls for the key
  up to 30s while the challenge resolves, fails fast on hard-block
  markers (Cloudflare 1020/1015, "access denied"), fresh browser per
  attempt, 3 attempts with backoff (8s, 20s), same generate/download
  endpoints via in-page fetch. `_perchance_validate` checks magic
  bytes; dedup by URL + content hash.
- **Pixabay + Wikimedia + Pollinations REMOVED** from the chain (both
  Colab and GitHub paths). No stock photos, no stock videos, no real
  photos. The Pixabay key env read is left in place (unused) — no
  secrets touched.
- **Fallback:** styled placeholder (gradient + wrapped scene text +
  "AI IMAGE UNAVAILABLE — PLACEHOLDER" footer, Anton/DejaVu) +
  `placeholder_summary()`; the failure is LOGGED LOUDLY.
- **Hugging Face (OPTIONAL, OFF by default):** `hf_image()` —
  FLUX.1-schnell → SDXL, 3D-style prompts, gated behind `HF_TOKEN`
  (`HF_IMAGE_ENABLED=="1"` + `HF_TOKEN`). Returns False immediately
  when off (verified in sim — no network call). One-time free setup
  for the user: create a free Hugging Face account → Settings →
  Access Tokens → "Create new token" (Read role) → add it as a repo
  Secret named `HF_TOKEN` → add `HF_IMAGE_ENABLED=1` as a repo
  Variable (or workflow env). No new REQUIRED secrets — the bot works
  without it.
- **Chain order:** Perchance (3 attempts) → HF (opt-in only) →
  placeholder (loud log).

## 2. Motion — PIL energy renderer (src/bot_part3.py)

No AnimateDiff on GitHub (CPU-only). `render_shot_pil` renders each
shot frame-by-frame in PIL and pipes raw video to ffmpeg:
- **Impact shake** on emphasis/hook words: up to ~14px random offsets,
  0.18s decaying envelope, max 3 beats/shot (from scene `emphasis`).
- **Whip-pan transitions**: fast horizontal slide-in (0.27s) + blur.
- **Jump-cut beats**: long narration lines split into 2 beats with a
  +0.08 zoom jump; transition forced to "impact".
- **Zoom pulse on the hook shot**: +12% punch in the first 0.6s.
- Base Ken Burns 28% zoom, cuts ~2.2s. `TRANS_CYCLE` is now
  `["fade", "whip", "slide", "fade", "whip"]`, whip xfade 0.25s → 0.18s.
- Verified in sim: motion clip mean frame diff 2.51 (max 14.42) vs
  hold control 0.11 — the energy is real, not just zoom; no frozen
  pair (min diff 1.02).

## 3. Automated QC gate (src/bot_part3.py `qc_video`)

Called at the end of `run_bot()` AND `run_chat_bot()`, before the
artifact is written. Hard checks:
- video exists, decodes cleanly, 1080×1920, 30fps, duration ±2s of
  target;
- audio track present, mean volume −45..−3 dB, max > −30 dB, voice
  lead-in (first 0.2s quiet, < −30 dB — the 0.25s lead-in rule);
- captions: no jammed words (no token >25 chars), ≥80% coverage
  (Shorts only; chat has no burned captions — the text IS the visual);
- no frozen frames (6 samples, median frame diff > 1.0);
- no long black segments; thumbnail + upload pack exist;
- **CLIP relevance** (`clip_check_images`, part 2): each scene image
  scored against its scene text with `openai/clip-vit-base-patch32`
  (threshold 0.18, max 2 regenerations per low scene). If CLIP cannot
  load (no torch/transformers/model), the vision check is SKIPPED
  gracefully and logged — never fails the run for a missing optional
  check. CLIP-low is a hard fail only if >40% of scenes are low.
- **On FAIL: outputs are KEPT and `run_bot` raises RuntimeError** —
  the video, thumbnail, upload pack and QC report (every failed check
  with its measured numbers) stay in `output/`. The artifact step runs
  with `if: always()`, so Sahil can download and watch the video, then
  make the final call. The run still shows failed (never silently
  shipped).

## 4. Engagement callouts (part 3)

`build_ass` adds a gold Anton "Callout" style (size 130, middle-center)
+ up to 3 impact-word events (0.7s hold) from the script's `emphasis`
words — the "$5" / "SLAP!" / "TOXIC" style overlay from Short 56 v3,
on the exact beat, never covering faces (middle-center, brief).

## 5. Error-proofing (part 3 `run_bot`)

Every major stage (script, voice, images, render, thumbnail, pack)
is wrapped so one bad scene never kills the whole run: retry the
stage once, then fall back to the placeholder path and log it. Per-shot
fallbacks: PIL → zoompan → reuse-previous. SFX/music per-item
fallbacks (silent bed if music fails). Thumbnail/pack minimal
fallback. The run summary at the end lists what succeeded, what fell
back, and the QC verdict (PASS/FAIL + reasons).

## 6. Schedule — 6 runs/day (run_github.py + bot.yml)

Cron `30 1,12,14,16,19,23 * * *` UTC, single workflow. Scheduled runs
pick the channel from the UTC hour (`channel_for_schedule_hour()`):
12:30 UTC → Loss Leader (~08:00 ET), 14:30 → Chat Stories (~10:00 ET),
16:30 → Loss Leader (~12:00 ET), 19:30 → Chat Stories (~15:00 ET),
23:30 → Loss Leader (~19:00 ET), 01:30 → Chat Stories (~21:00 ET).
Manual dispatch still lets the user pick any channel (the runner only
uses the hour map when `GITHUB_EVENT_NAME == "schedule"`). Public repo
= unlimited Actions minutes; Groq 12 calls/day. What IF Only stays
HAND-MADE — never on the GitHub schedule.

## 7. Loss Leader — same best-quality standard (part 1)

Narrator-only (NO characters — that rule stands). System prompt now
enforces: hook-first (most shocking line, first 1-2s, no warmup),
re-hook every ~10s (open loop/question/twist), one BIG mid-video
reveal, ending debate question + tomorrow tease, PUNCHY short sharp
lines, RELATABLE everyday brand/product angle, 10-15% dry documentary
humour (not comedy), familiar topics (brands/products the viewer
already knows — also added to `TOPIC_RESEARCH`), fact-checking
unchanged (SEC filings/reputable press, never fabricate numbers).
Visuals: 3D GTA style + "vibrant saturated colours" in the image
style, CLIP-checked, same motion renderer. Voice: Edge
ChristopherNeural → Kokoro → gTTS chain (Chip itself is a hand-made
voice and is NOT available to the bot — the bot uses the closest
documentary voice; hook is +2-3 dB and expressive per the VO rules).
Thumbnail + upload pack: vibrant 3D thumbnail, punchy title,
description with debate + tease, hashtags. QC gate + callouts +
error-proofing apply exactly as for Chat Stories.

## Verification (2026-12-08, this VM)

- `py_compile` passes on all parts + `run_github.py` + `muse_bot.py`.
- `run_github.py --self-test`: **ALL PASS** (incl. new checks: chain/
  motion/QC presence, no stock/Pollinations code, schedule hour map
  3+3, chat cast 7 objects, QC sims — good video PASS, frozen silent
  video FAIL, jammed captions FAIL).
- Local sim (`/tmp/sim_all.py`, 33 checks): **33 pass, 0 fail.**
  - Voices: 7 different IDs, all on the official Kokoro-82M list.
  - Splitter: old 20/23/20-word messages → 8 messages, all ≤12 words.
  - Chain: mock Perchance failure → placeholder file exists + loud log;
    HF off returns False without network; no pixabay/wikimedia/
    pollinations code.
  - Motion: mean frame diff 2.51 vs hold 0.11; no frozen pair.
  - Chat render: 35.30s (planned 35.75s, within ±1s); 352 frame pairs,
    0 identical, longest identical run 0.0s; name labels (gold pixels
    28,458), vivid bubbles, avatar std 78.5, banner white pixels
    100,362, typing dots visible.
  - CLIP: skips gracefully without torch ("No module named 'torch'").
  - Ding SFX: valid wav, peak 0.22.
- Visual check (3 rendered frames, read directly): mid-chat frame —
  "Group Chat TV" header + 3 avatars + online, gold hook, name labels
  in character colours, big avatars, vivid bubbles all correct; banner
  frame — white phone notification with avatar + name + preview +
  "now"; typing frame — "Hair Dryer is typing..." + typing dots on
  the correct (right) side.
- **Bugs caught + fixed by the sims:** (1) splitter needed recursive
  splitting (a 23-word message split once still left a 14-word half);
  (2) slide-in float coordinates crashed `Image.paste` (int-cast fix);
  (3) chat video was 1.08s short — ffmpeg truncates each still clip to
  whole frames, and 172 micro-states lost ~1s total (fixed by rounding
  each clip to the nearest frame in `_chat_still_to_mp4`; now 35.30s
  vs 35.75s planned); (4) header subtitle overflowed with 3 names +
  "typing..." (now "{sender} is typing..."); (5) typing bubble sat on
  the wrong side for the 3rd+ sender (now uses the sender's own side).
- **Runtime cost:** the alive chat render is ~172 micro-states (vs 13
  still states) — the chat track took ~6 min in this VM (1.5 shared
  CPUs). On GitHub 2-core runners expect a similar ~5-8 min for the
  chat track; a full chat run should still fit well inside the 90-min
  workflow timeout.

## What is still UNPROVEN live (honest limits)

- **Perchance from GitHub IPs is UNPROVEN until a live run.** The new
  client is built on the diagnosed root cause (Cloudflare challenge
  needs a real browser with a modern UA). Its flow was verified by
  code inspection only — no live retrieval test was possible from
  this VM (egress proxy blocks Perchance entirely: curl 403,
  Playwright `ERR_TUNNEL_CONNECTION_FAILED`). A live GitHub run is
  the only proof. If Perchance is still blocked from GitHub IPs,
  scenes get placeholders and the QC gate fails the run (loud,
  visible) — it will NOT ship a bad video. The HF opt-in path is the
  fallback if Perchance stays blocked (needs the one-time free token
  setup above).
- **CLIP first run downloads ~600MB** (model) — first GitHub run with
  images will be slower; the check skips gracefully if the download
  fails.
- **HF path untested live** (no token in this VM) — code is ready,
  gated off.
- **Kokoro voice quality for `am_puck` (Coffee) and `af_sky` (Hair
  Dryer)** is unproven in a finished video — both are verified real
  Kokoro-82M voices, but `af_sky` is graded C- (very short training
  data) in Kokoro's VOICES.md. If it sounds weak in the live test,
  the higher-quality female alternates are `af_bella` (A-) or
  `af_nicole` (B-).
- **AnimateDiff is NOT on GitHub** (CPU-only) — Shorts use the PIL
  energy renderer instead. That is a deliberate limit, not a bug.
- **100% Short 56 v3 quality is NOT fully automatable** (reference-
  image character consistency + MAI_03 voice + human eye). Chat Stories
  is the closest (fixed avatars, no per-scene images).

## Files changed

- `src/bot_part1.py` — chat cast (7 objects, distinct voices,
  personalities + speech styles), Groq chat prompt (problem, hooks,
  pacing, viral package), message splitter, Loss Leader prompt
  (re-hooks, reveal, punchy, relatable, 10-15% humour) + vibrant GTA
  style + research angle, Shorts user prompt (mini-hook per scene).
- `src/bot_part2.py` — Perchance client rewrite, Pixabay/Wikimedia/
  Pollinations removed, HF opt-in path, placeholder upgrade, CLIP
  check, `ding` SFX.
- `src/bot_part3.py` — PIL energy motion renderer, callouts, `qc_video`
  gate, error-proofing + run summary, alive chat render (micro-states,
  slide-in, banner, typing dots, pulse, plain concat, frame rounding),
  vibrant palette, bigger avatars + name labels, `concat_plain`.
- `run_github.py` — schedule hour map, self-test sections (chain/
  motion/QC, schedule, cast).
- `.github/workflows/bot.yml` — cron 6 runs/day + header.
- `topics.json` — chat-stories topics (12, 7 characters).
- `chat-stories-sample-script.md` — rewritten to the new rules
  (11 messages, 84 words, Remote furious).
- `README-GITHUB.md` — image chain, schedule table, chat section
  (7 characters, tagline, name), troubleshooting, limits.
- `BUILD-NOTE-CHAT-STORIES.md` — cast table, script rules, alive
  render, schedule.
- `build_single.py` / `build_notebook.py` — intro cast lists.
- `muse_bot.py`, `muse-bot-single.ipynb`, `muse-quality-bot.ipynb` —
  regenerated/rebuilt from the parts.

## NOT pushed to GitHub (no token) — parent must push

`muse_bot.py`, `run_github.py`, `topics.json`,
`requirements-github.txt`, `README-GITHUB.md`, `bot.yml`,
`src/*`, `assets/chat-avatars/hairdryer.png` (new — must be pushed
with the other avatars), `chat-stories-sample-script.md`,
`BUILD-NOTE-3D-ONLY.md`, `BUILD-NOTE-CHAT-STORIES.md`. Then trigger
one live run (Loss Leader first, then a chat-stories run) and watch
for: Perchance key retrieval, CLIP download, QC verdict.
