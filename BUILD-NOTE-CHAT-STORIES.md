# BUILD NOTE — Chat Stories channel (2026-12-08)

New bot profile **`chat-stories`**: text-message conversations on
screen, between fixed everyday-object characters. Built because the
user called the PurffleShorts octopus chat demo "thik" and asked to
TRY a conversation channel — done PROPERLY, with real characters.

## Why this format fits the bot's limits

- The visual IS the chat (bubbles + fixed avatars) — it needs **NO
  per-scene AI images** and **NO AnimateDiff**, so it runs fine on
  CPU-only GitHub Actions (where AnimateDiff is impossible).
- Characters stay consistent because the **same 6 avatar images**
  are generated once and reused in every video — never regenerated
  per video.
- Voice switching per message gives it life: each character has a
  distinct Kokoro voice.

## Characters (7, ALL objects — cast revised Dec 8, user feedback)

Boss + Mom were REMOVED (people in an objects' chat felt weird).
The cast is now all objects — the "human" stays off-screen and the
objects complain about him, which is the relatable core. Each
character has a DISTINCT personality + speech style (user, Dec 8:
"har kisi ka apna character hona chahiye, tabhi log judenge") — the
Groq prompt names each personality + example line, and the script
must make it obvious who is speaking from the words alone. Each
Short uses 3-4 characters (never all 7 at once).

| Character | Personality | Speech style | Kokoro voice | Speed | Name colour |
|---|---|---|---|---|---|
| Charger (Phone Charger) | EXHAUSTED, sarcastic | slow, defeated | `am_adam` | 0.95 | `FFD21F` gold |
| Remote (TV Remote) | ANGRY, furious | SHOUTS in caps, explodes | `am_fenrir` | 1.05 | `4FC3F7` light blue |
| Router (WiFi Router) | DRAMATIC, drama queen | over-the-top farewells | `am_echo` | 1.05 | `BA68C8` purple |
| Fridge | CHILL, calm | short calm lines, judges quietly | `am_liam` | 0.90 | `81C784` light green |
| Coffee | HYPER, jittery | fast, interrupts, short bursts | `am_puck` | 1.15 | `C68A4B` coffee brown |
| AirPods | ANXIOUS pair | worried, panicky | `af_heart` | 1.05 | `E8E8E8` white |
| Hair Dryer | GEN Z GIRL, sassy | "bestie", "literally", "no cap", "slay", "it's giving", "periodt" | `af_sky` | 1.05 | `F48FB1` pink |

Avatars: `assets/chat-avatars/` — `charger.png`, `remote.png`,
`router.png`, `fridge.png`, `coffee.png`, `airpods.png`,
`hairdryer.png` (pink 3D Pixar hair dryer with bow/lashes/lipstick).
Stylized 3D Pixar-style, 1600×1600 PNG, plain dark background.
Charger matches the Short 56 character (exhausted, taped bent neck).
Coffee + AirPods + Hair Dryer avatars were generated + pushed to the
repo already — do NOT regenerate them. **Hair Dryer avatar must be
pushed to GitHub with the others** (it is in the local folder; the
bot downloads avatars from the public repo at runtime if the local
checkout lacks them, but the file must be in the repo).

**Voice clash fix (Dec 8):** Coffee was `am_echo` @1.15 and Router
is `am_echo` @1.05 — SAME voice ID, different speeds is NOT distinct
enough. Coffee is now **`am_puck`** (verified real Kokoro-82M
American English male voice, grade C+ — better than `am_echo`'s D;
playful/energetic fits hyper coffee). **Remote speed 0.90 → 1.05**
(faster + louder for anger). All 7 voices are now DIFFERENT voice
IDs — the code has a RULE comment enforcing this. Kokoro is
neural/natural-sounding (much better than gTTS) — that is the
"natural" the user wants; the bot never switches to gTTS for chat
unless Kokoro fails outright.

Kokoro voice IDs were verified against the real Kokoro-82M American
English list (2026-12-08 web search). Note: one source grades
`am_adam` F+ and `am_echo`/`am_liam` D (lowest training data) — the
code falls back per-message to `am_adam`, then to gTTS, so a weak
voice never kills a run. **`af_sky` (Hair Dryer) is verified real but
graded C- with very short training data** — if it sounds weak in the
live test, the higher-quality female alternates are `af_bella` (A-)
or `af_nicole` (B-).

**Channel name + tagline (Dec 8):** YouTube rejected "The Group
Chat" as a channel name. User PICKED **"Group Chat TV"** (handle: try
@GroupChatTV, or @TheGroupChat if available). New tagline: **"They
talk. You watch."** The bot profile display + in-video header now
say "Group Chat TV".

## Script (Groq) — problem-centered, hooks everywhere, fast, viral

`CHAT_JSON_SPEC` asks for: `problem` (one sentence, from the
character's pain list), `hook_line`, 8–12 `messages` (each: `sender`,
`text`, `emotion`), `debate_question` (who has it worse?), `tease`,
`title`, `description`, `hashtags`, `thumbnail_text`. The system
prompt enforces the user's rules (Dec 8):

- **PROBLEM-CENTERED:** one problem per conversation, from the
  character's pain list (Charger: bent neck / yanked / 1% / thrown;
  Remote: slapped / sat on / lost in couch / dead batteries; Router:
  dies in power cuts / blamed for buffering; Fridge: midnight
  snackers / judged; Coffee: drunk at 7 AM, blamed when human is
  still tired; AirPods: one lost, one at 0%, case missing). The hook
  IS the problem; every message relates to it; no random chit-chat.
- **HOOKS EVERYWHERE:** hook in message 1 + mini-hook/re-hook every
  2-3 messages (open loop, question, twist, absurd reveal); one BIG
  mid-conversation twist; one head fake; zero filler messages.
- **FAST PACE:** every message 1 line, MAX 12 WORDS; total 80-120
  words (~3s per message, Short lands 30-40s). Code enforces it too:
  `_split_long_chat_messages()` splits any message over 12 words
  into two quick messages from the same sender (split at punctuation
  near the middle, else the middle word), logged as PACE SPLIT.
- **VIRAL PACKAGE:** every message must be PUNCHY (short, sharp,
  ends on the strongest word, no filler) + FUNNY (joke / absurd
  exaggeration / savage comeback in every message, or at minimum
  every other — never two straight/boring in a row) + RELATABLE
  (universal human behaviour everyone has done). Self-check line in
  the prompt: "Before finishing, re-read every message — is it
  punchy, funny AND relatable? If not, rewrite it."
- End: debate question + "Next time, ..." tease. NEVER say
  "subscribe". Human never in the chat.

`generate_script` has a chat branch: parses `messages`, normalizes
senders via `_chat_sender()` (fuzzy: "charger", "phone charger",
"my charger" → "Charger"; unknown → "Charger" as default speaker,
logged), caps at 12 messages, splits long messages, converts
messages into pseudo-scenes so the rest of the pipeline (voice
timing, upload pack) works unchanged. `_fallback_chat_script()`
returns a hardcoded Charger vs Remote conversation (6 messages) if
Groq fails — the run never dies for a bad script.

Topic research: `TOPIC_RESEARCH["chat-stories"]` niche prompt
(funny everyday-object / relatable-life conversations, absurd
twists, broad appeal, US audience). `TOPIC_BANK["chat-stories"]`
has 12 starter topics (no Boss/Mom); `topics.json` mirrors them.

## Voice (per-message)

`_synth_chat_kokoro()`: for each message, synthesize ONLY that
line with THAT character's voice + speed, then join the clips with
a 0.35s typing gap between messages (the gap is where the typing
indicator "..." shows on screen). Per-message failure → that
character's line falls back to `am_adam`; if all Kokoro fails →
gTTS single voice for the whole script (never raises). `synth_voice`
has a chat branch calling this.

## Render (src/bot_part3.py) — ALIVE + VIBRANT (Dec 8 upgrade)

`run_chat_bot()` — the chat branch of `run_bot()` (triggered by
`prof["chat"] == True`). **No scene images, no AnimateDiff, no
burned karaoke captions** (the chat text IS the visual).

- **VIBRANT palette:** deep indigo background `(13,18,48)`, vivid
  indigo header `(30,42,110)`, vivid blue-violet left bubbles
  `(52,66,168)`, vivid emerald right bubbles `(0,158,112)`, gold
  hook `(255,210,31)`, vivid purple debate card `(58,28,110)`.
  White text on vivid bubbles = high contrast, readable on phone.
- **Instantly identifiable:** avatars are now 120px (was 84px) and
  every bubble has the character NAME label ABOVE it in that
  character's colour (group-chat style) — avatar + name + colour
  together = unmistakable in one glance. Name is drawn outside the
  bubble; bubble height includes the name row (`CHAT_NAME_H = 48`).
- **ALIVE render** (`render_chat_video`, micro-states, hard-cut
  `concat_plain` — no crossfades, the animation IS the frame change):
  - typing indicator before EVERY reply: 3 dot phases cycling
    (~0.12s each, total ≤0.35s gap), header subtitle switches to
    "typing..." while it shows;
  - slide-in: the newest bubble rises 70px into place over 3 frames
    (0.24s), with the auto-scroll animated across the same 3 frames
    (scroll offset interpolated from the previous list to the new
    one — `_chat_measure()` exposes the offset);
  - notification banner: a white phone-style banner (sender avatar
    + name + message preview + "now") slides in for the first ~1s
    of each message, plus a **ding SFX** (`make_sfx("ding")` — bright
    two-tone chime, E6→B5) at the same moment as the pop;
  - gaps ≤0.35s, no dead air — every 0.35s window has a visual
    change (dots cycle / bubble slides / banner appears).
  - Total duration is UNCHANGED (animations are carved out of each
    state's own duration), so audio sync is exact.
  - States: title-only (0.25s, covers the voice lead-in) → typing
    micro-states → slide-in micro-states → banner + settled →
    debate-card hold (2.5s).
  - Thumbnail is taken from a mid-chat state (several bubbles
    visible).
- `run_chat_bot()`: builds SFX (pop/hit/tick/whoosh/**ding**), music
  bed, chat video track, then `mix_audio` with a **ding + pop at the
  start of every message** (+ a hit at 0.25s), muxes WITHOUT
  `-shortest` (uses `total_dur` explicitly, since the debate hold
  extends past the voice), generates thumbnail + upload pack, runs QC.

Profile: Entertainment, 1080×1920, 30fps, Shorts. `get_profile`
aliases: `chat-stories`, `chatstories`, `chat`. Channel name is
**Group Chat TV** (user picked Dec 8); handle to try: @GroupChatTV.
The channel has NOT been created yet — the user must create it.

## Wiring + schedule (6 runs/day, 3 Loss Leader + 3 Chat Stories)

- `bot.yml`: `chat-stories` in `workflow_dispatch` channel options.
  Schedule is now 6 runs/day — cron `30 1,12,14,16,19,23 * * *`
  UTC. The runner picks the channel from the UTC hour
  (`channel_for_schedule_hour()` in `run_github.py`: 12:30 LL,
  14:30 Chat, 16:30 LL, 19:30 Chat, 23:30 LL, 01:30 Chat; manual
  dispatch still lets the user pick any channel). What IF Only stays
  hand-made — never on the GitHub schedule.
- `run_github.py --self-test`: bank check now expects 4 channels
  (76 topics) + a chat check (profile, `CHAT_CHARACTERS`,
  `render_chat_video`, `run_chat_bot`, `_synth_chat_kokoro`) + a
  schedule hour-map check (3 LL + 3 Chat, unknown hour → LL).
- `build_notebook.py` / `build_single.py`: CONFIG channel comment
  + intro table row for `chat-stories`.
- `README-GITHUB.md`: Chat Stories section + how to run it +
  `assets/chat-avatars/` in the upload list + files table + 6-run
  schedule table.

## What was NOT touched

AnimateDiff work, What IF Only / Forgotten Version profiles.
`upload_youtube.py` (auto-upload) is being handled separately —
**auto-upload was REVERSED by the user on 2026-12-08** ("Auto upload
nhi dalna GitHub pr"); this channel is manual upload like the rest.
(Loss Leader WAS touched in this build — same best-quality standard:
re-hooks, mid reveal, punchy lines, relatable angle, 10-15% humour,
vibrant GTA style. See BUILD-NOTE-3D-ONLY.md §7.)

## Verification (2026-12-08)

- `py_compile` passes on all parts + `run_github.py` + `muse_bot.py`.
- Local 5s chat-render simulation: bubbles + avatars + voice lines
  line up (see test below). **QC catch fixed during the sim:** the
  right-side avatar circle overlapped the right bubble and covered
  the end of the first line ("...in the middle of" lost its "of").
  Fixed by moving right-side bubbles left of the avatar
  (`1080 - 30 - CHAT_AV_SIZE - 16 - bw`); re-rendered and visually
  confirmed the text is fully visible with a clear gap.
- `run_github.py --self-test`: 10/10 PASS.
- `muse-bot-single.ipynb` uploaded to Drive IN PLACE (same file ID
  `1DcUNNarJbIEpLwT_R5e-DG8kBX4O06Rm`; Drive size 155,268 bytes =
  local size exactly). Drive upload method found in the Google Drive
  connector doc: `hatch_gws_cli drive files update --upload`.
- Avatars must also reach the GitHub repo (`assets/chat-avatars/`)
  for the bot to use them at runtime — local files only so far; the
  parent needs to arrange the upload (or the bot falls back to the
  public raw.githubusercontent URL, then to a PIL placeholder).

## Verification — 2026-12-08 rebuild (3D-only + alive + 7 cast)

- `py_compile` passes on all parts + `run_github.py` + `muse_bot.py`.
- `run_github.py --self-test`: **ALL PASS** (incl. QC sims: good video
  PASS, frozen silent video FAIL, jammed captions FAIL; schedule hour
  map 3+3; cast 7 objects).
- Local sim (`/tmp/sim_all.py`, 33 checks): **33 pass, 0 fail** — see
  BUILD-NOTE-3D-ONLY.md for the full list (voices, splitter, chain,
  motion, chat render 35.30s / 352 frame pairs / 0 identical, name
  labels, vivid bubbles, avatar std 78.5, banner, typing, CLIP skip,
  ding).
- Visual check (3 rendered frames, read directly): mid-chat frame —
  "Group Chat TV" header + 3 avatars + online, gold hook, name labels
  in character colours, big avatars, vivid bubbles all correct; banner
  frame — white phone notification with avatar + name + preview +
  "now"; typing frame — "Hair Dryer is typing..." + typing dots on
  the correct (right) side.
- **Bugs caught + fixed by the sims/visual checks:** (1) splitter
  needed recursive splitting; (2) slide-in float coordinates crashed
  `Image.paste`; (3) chat video 1.08s short from ffmpeg frame
  truncation (fixed by rounding each clip to the nearest frame);
  (4) header subtitle overflowed with 3 names + "typing..." (now
  "{sender} is typing..."); (5) typing bubble sat on the wrong side
  for the 3rd+ sender (now uses the sender's own side).
- The notebooks were rebuilt from the parts (`muse-bot-single.ipynb`
  214 KB, `muse-quality-bot.ipynb` 218 KB) — **NOT re-uploaded to
  Drive in this session** (parent to upload in place, same as before).
- Avatars: `hairdryer.png` is in the local folder (1,276,782 bytes)
  and must be pushed to the GitHub repo with the others.

## Honest limits

- Chat format is PROVEN (1M–50M-view examples exist) but viral is
  never guaranteed — do not promise it.
- Voices are Kokoro, not the locked MAI_03/Chip voices; per-message
  fallback is gTTS single-voice.
- No real animation — bubbles slide/pop in, typing dots cycle, banner
  slides, online dot pulses, avatars are static circles. The format's
  strength is consistency + low compute, not full motion.
- The first live GitHub run for `chat-stories` has NOT happened yet
  (Loss Leader run 47999052728 succeeded 2026-12-08, but that was a
  normal Short, not a chat video). The first chat run must be
  watched before calling it good.
