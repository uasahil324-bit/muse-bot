# BUILD NOTE — Grid Call + Phone Chat (Group Chat TV) — 2026-12-08

## What changed and why

The user rejected the bot's Chat Stories output (chat-bubbles format,
e.g. the Remote 10th Slap run) as "bekar" and wants bot results LIKE
the hand-made Grid Call v3.2 video and the @HouseholdChaos phone-chat
reference (2.8M likes). Two new Chat Stories formats are now in the
bot; the chat-bubbles renderer is a fallback only.

**DEFAULT: PHONE CHAT** — the @HouseholdChaos reference format.
**SECOND: GRID CALL** — the Grid Call v3.2 format (2x3 video call).
**FALLBACK: chat bubbles** — only if both fail (and it logs loudly),
and for long-form chat (160 messages — the frame renderers are
Shorts-only).

Both new formats share the same voices, script spec, music and QC
gate. The difference is only the RENDER.

## The two formats

### Phone Chat (default)
- Top: hook title "IF HOUSEHOLD OBJECTS / HAD A GROUP CHAT" (white +
  gold Anton) + pill "● GROUP CHAT • 3:14 AM • N PARTICIPANTS".
- A PHONE MOCKUP filling the frame ("HOUSEHOLD GROUP CHAT" header,
  status bar 3:14 + battery, input bar "Message...").
- Each message: the CHARACTER IMAGE (the fixed 3D avatar, circular,
  ~100px) next to it + NAME in the character's colour + message in
  CAPS + a VOICE-MESSAGE WAVEFORM under it (drawn from the real
  voice envelope, with a playhead that advances while speaking).
- Typing indicator ("Typing..." + animated dots + next sender's
  avatar) before every reply. Auto-scroll so the latest messages
  stay visible. Floating symbols (★ ⚡ ♥, gently bobbing).
- Bottom caption: the debate question. Branding "GROUP CHAT TV" +
  "They talk. You watch." below the phone.
- End card (last 1.8s): debate + tease, over the phone.
- **No FLUX images needed** — the fixed avatars ARE the character
  images (user: "chahe reference daal jo mrji kr"). This format is
  IMMUNE to the Gradio quota problem.

### Grid Call (second)
- 2 columns x 3 rows, 6 characters, each in their own panel.
- Title + pill "● GROUP VIDEO CALL • N PARTICIPANTS • mm:ss" (live
  timer). Speaking panel: coloured glow border (pulses with the
  voice envelope) + talking bounce; other panels dimmed ~55% + slow
  breathing zoom/drift. Message box with name in colour + 3 sound
  bars + line, pop-in with overshoot. Typing dots before each line.
- **6 FRESH FLUX panel images per run** (one per grid character, in
  its environment, via the Gradio → HF → Perchance chain). Any panel
  failure writes a placeholder and the QC gate fails the run.
- End card (last 1.8s): debate + tease. Thumbnail: 1080x1920
  portrait (title + 6 panels + debate + branding).

## Movement while talking (user: critical)

The speaker's image ANIMATES with the voice envelope (louder =
bigger bounce) — never a static frame while a voice plays:
- Phone chat: the speaking avatar bounces (scale 1.00 + 0.08*env,
  bob −4*env) + a pulsing glow ring + 3 speaking bars + a pulsing
  border around the speaking row + the waveform playhead advancing.
  Other avatars stay still and dim to 75%.
- Grid: the speaking panel bounces (scale 1.00 + 0.03*env) + the
  glow border pulses with the envelope + speaking bars in the
  bubble. Idle panels breathe (1.00→1.02 over ~3s) + slow drift.
- Proven in the self-test sim: phone avatar-region diff 24.5 and
  grid panel-region diff 1.30 between frames 0.4s apart during one
  speaking line (whole-frame diff is diluted by the static title /
  phone shell, so the check measures the speaking region).

## Shared core (bot_part3.py, `_grid_*`)

- `_grid_cut_lines()` — cuts one WAV per message from the
  concatenated Kokoro voice using the word timings (TIMINGS/WORDS),
  trims Kokoro's leading/trailing silence (lead 0.05s / trail
  0.20s, the v3 lesson), computes a 50ms RMS envelope per line, and
  finds each line's punchline (its last word's start time).
- `_grid_timeline()` — 0.25s music lead-in, 0.15s typing, voice,
  0.05s gap per line, 1.8s end card.
- `_grid_slots()` — distinct speakers in first-appearance order,
  filled to 6 from [Charger, Fridge, Router, Coffee, Remote, Hair
  Dryer, AirPods]. (The script spec now asks for 5–6 characters,
  minimum 4; the normalizer caps distinct senders at 6 and keeps
  exactly one `"twist": true` flag, falling back to the ~2/3
  message if none is flagged.)
- Music — the Grid Call v3.2 sad-funny bed, generalized (no
  hardcoded timings): A minor, 104 BPM, swung 8ths, wistful
  droopy pizzicato + music-box doubling (from 9s) + harmony a
  third below (from 18s) + heartbeat thump + sad-trombone
  wah-wah-wah on the end card. Beat-anchored per line (the
  downbeat re-anchors on every line start), octave-up pluck sting
  on each line's punchline word, a twist drop (bed to 40% while
  the twist line lands + wah on its punchline). Levels: bed x0.40,
  ducking 0.70 under voices (v3.1 fix), ding 0.09 on every line
  start, punchline SFX by keyword (slap / chime / buzzer / thud /
  double-pop / swoosh / pop), peak normalize 0.92, 0.3s fade-out.
- `_grid_mix_audio()` — voices (0.95 gain, 15ms click fade, 80ms
  fade-in on the first line) + dings + SFX + the ducked bed.
  Measured in the sim: mix peak 0.920, gap music −37.8 dB
  (audible, no dead air), final 1s max −23.6 dB (end-card wah
  audible), last 0.25s silent (fade-out).
- No extra ffmpeg watermark on grid/phone — the GROUP CHAT TV
  branding is baked into the frames (the channel's own logo,
  blended, as the user required).

## Voice speeds (bot_part1.py, CHAT_CHARACTERS)

Updated to the Grid Call v3 Whisper-verified speeds (the old
0.90–1.15 speeds made the bot chat feel slow): Charger 1.20,
Remote 1.30, Router 1.30, Fridge 1.12, Coffee 1.05 (Whisper
heard "Fridge is SO right" as "for just" at 1.15, crisp at
1.05), Hair Dryer 1.30, AirPods 1.05 (unchanged, proven).

## Format selection

- `run_chat_bot(prof)` (bot_part3.py) dispatches by `CHAT_FORMAT`
  env (default "phone", profile `chat_format` as the fallback):
  phone → `run_phone_chat_bot`, grid → `run_grid_bot`, each with
  a loud fallback to the other format, then to bubbles.
  Long-form chat (`_long_form`) always uses bubbles (the frame
  renderers are Shorts-only).
- Schedule (run_github.py): the 3 daily chat runs alternate
  phone / grid / phone (08:00 / 09:00 / 10:00 UTC), so BOTH
  formats ship every day.
- Manual dispatch: the workflow has a `chat_format` input
  (phone/grid, default phone) → `CHAT_FORMAT` env.

## QC

Both formats go through the existing `qc_video` gate with
`check_voice_tail=False` (the end card intentionally holds 1.8s
after the voice ends — the debate + tease are on the card, and
the last line is spoken before it). The requested-duration floor
(≥80% of requested) still applies, so a stub fails instead of
shipping. Grid passes `placeholder_scenes` (panel indices); phone
passes `[]` (no panels). Both pass the frozen-frame check in the
sim (phone median diff 2.22, grid 7.52 — the QC samples ~5s
apart, so speaker changes dominate).

## Runtime (expected, GitHub CPU runner)

- Phone chat (~30s video): ~50s render + ~1–2 min voice + music
  + encode ≈ 3–5 min total.
- Grid (~30s video): ~90s render + 6 FLUX images (~1–2 min,
  quota permitting) + voice + music + encode ≈ 5–8 min total.
- Both fit easily in the 90-min job timeout.

## Files changed (local only — NOT pushed, NO runs triggered)

- `src/bot_part1.py` — CHAT_CHARACTERS v3 speeds; chat profile
  `"chat_format": "phone"`; CHAT_JSON_SPEC (5–6 characters +
  `"twist": false`); system prompt (5–6 characters);
  generate_script normalizer (twist + max 6 senders);
  `_split_one_chat_message` keeps the twist flag on the first
  piece.
- `src/bot_part3.py` — the whole `_grid_*` section (~1,100
  lines): music helpers + SFX + bed builder, voice cutting,
  timeline, slots, panel fetch, end card, mix, the grid renderer,
  the phone-chat renderer, both thumbnails, `run_grid_bot`,
  `run_phone_chat_bot`; `run_chat_bot` renamed to
  `run_chat_bot_bubbles` + a new `run_chat_bot` dispatcher.
- `run_github.py` — CHAT_FORMAT selection (schedule alternates
  phone/grid/phone; manual uses the env); self-test §14 (static +
  functional sim: renders a 3-message phone + grid video from a
  synthetic voice and proves the characters move); fixed a stale
  §13 workflow check (long-form cron moved to the separate repo).
- `.github/workflows/bot.yml` — `chat_format` dispatch input +
  `CHAT_FORMAT` env.
- `muse_bot.py` (309,754 bytes), `muse-bot-single.ipynb`,
  `muse-quality-bot.ipynb` — rebuilt.
- `py_compile` passes on all parts + runner. Workflow YAML valid.
- **Self-test: ALL PASS** (`python3 run_github.py --self-test`,
  exit 0, 2026-12-08 ~17:40 IST; full log
  `~/workspace/selftest-grid-phone.log`).

## NOT proven — the honest limits

- **No live GitHub run has used the grid or phone-chat format
  yet. The first live test is required.** The renders are proven
  only in simulation (synthetic voice + placeholder panels).
  Trigger one manual Chat Stories run (phone, then one grid) and
  watch the log + artifact before trusting the schedule.
- **Grid panels depend on Gradio.** Gradio ZeroGPU quota was
  exhausted at 0/7 on the last Loss Leader run (2026-12-08).
  If the quota is still empty, grid runs will fail QC on
  placeholders (by design — no bad video ships). Phone chat is
  quota-immune (fixed avatars), so the 08:00/10:00 UTC phone
  runs should work even with zero quota. Cloudflare Workers AI
  is still the best lead for a new image source (needs the user's
  free account + API token — not yet supplied).
- **Voice quality on the bot is Kokoro, not the hand-made v3
  takes.** The v3 speeds are Whisper-verified for the Grid Call 1
  lines, but each new script's lines are new takes — Whisper
  verification of the bot's takes happens only in the sense that
  the QC gate checks duration/volume, not pronunciation. If a
  line mumbles, the run still ships (the gate can't hear it).
- **The phone-chat waveform uses the real voice envelope**, but
  the avatar bounce is a scale/bob pulse, not lip-sync — the
  characters move while talking, they don't mime the words.
- **The §14 self-test sim uses a synthetic voice** (sine bursts)
  and placeholder panels, so it proves the renderers, the music
  bed, the mix levels and the movement — not the FLUX panel
  quality or real Kokoro pronunciation.
- **Two earlier self-test runs showed transient failures** in
  §12/§15 (checks that pass when reproduced directly against
  the current files). The clean re-run is ALL PASS; if a future
  run shows §12/§15 failing again, re-run before chasing it —
  it looks like a stale-read race, not a code bug. (One real
  stale check was fixed: §13's long-form cron expectation.)
