# BUILD NOTE — It Happened To Me (Relationship Stories) — 2026-12-08

New bot profile **`relationship-stories`** (5th channel, "It Happened
To Me") + schedule expanded to **9 runs/day** (3 Loss Leader + 3 Chat
Stories + 3 Relationship Stories, all in the morning batch, all
videos ready before the first post).

## Why this channel (data, Dec 8, 2026)
- Returbe Dec 2026: Relationship Stories is the **fastest faceless
  niche** — 1,009,577 views/day, median 4.8M views, 87.5% of winners
  under 7 days old.
- Veedio: AI comedy median 21.5M (highest), What If 525K/day.
- Competition: Charlotte Dobre 2.52M subs (on-camera), Cake Lovers
  1.3M (faceless AI), Joce Bedard 214K / $5.3–16K/mo (Reddit
  relationship stories, RPM $2–6), Redditor 613K (75-min long-form),
  Revenge Vault 794 subs / 1M views (11-min revenge dramas).
  Betrayal/revenge = 21x YoY growth, fastest-growing category.
- GAP: nobody does Shorts-first + 3D visuals — all competitors are
  long-form (11–75 min) with static/stock visuals.
- RPM: long-form $2–6/1K, Shorts ~$0.07/1K. LOW RPM niche — money
  comes from VOLUME + long-form. Loss Leader (finance $12–30 RPM)
  stays the money channel.
- Strategy: Shorts FIRST (3/day, 45–60s) for fast growth; long-form
  (1–2/week, 8–12 min) AFTER 1,000 subs for money. Angle:
  BETRAYAL → TWIST → JUSTICE.

## Profile (`src/bot_part1.py` — PROFILES["relationship-stories"])
- Display "It Happened To Me", handle @ItHappenedToMe, Entertainment,
  Shorts 1080×1920, pace 2.2s, 45–60s, ~110–130 words, 9–11 scenes
  (`n_scenes: 10`, `wpm: 150` — `generate_script` reads both from
  the profile now; other profiles keep the old 165 wpm / 7 scenes).
- Script spec (system prompt): hook-first BANGER statement in the
  FIRST line, with NUMBERS where possible (dollar amount / price /
  count); HIGH STAKES in every scene (money, property, family,
  marriage, freedom); a NEW shocking detail every scene (mini-hook
  every 2–3 scenes, zero filler); ONE BIG mid-video TWIST that
  REFRAMES everything; debate question ("Was I wrong to...? Comment
  below") + "Tomorrow..." tease. First person throughout. Relatable
  everyday family situations.
- Visual style: 3D Pixar-style illustrations, dramatic lighting,
  BURGUNDY + GOLD palette. EVERY image_prompt MUST repeat the SAME
  character descriptions word-for-word for consistency (Perchance
  takes no reference image — this is best-effort, not a lock).
- Voice: Edge `en-US-AriaNeural` (warm female) first; Kokoro
  **`af_bella`** is the real narration voice — verified real
  Kokoro-82M American English voice (official VOICES.md: female,
  Target Quality A, HH hours training, Overall Grade A-). `_synth_kokoro`
  now reads `prof["kokoro_voice"]` / `prof["kokoro_speed"]` instead
  of hardcoding `am_adam`. Fallback if it fails: am_adam, then gTTS.
- Captions: white Anton words, gold emphasis (#FFD21F). Big impact
  callouts (max 3) are WHITE text on a solid BURGUNDY box
  (`callout_primary: FFFFFF`, `callout_back: 8A1538`,
  `callout_border_style: 3` = opaque box, `callout_outline: 10` =
  box padding). Plain burgundy TEXT on dark scenes is unreadable,
  so burgundy only ever appears as a box, never as text.
  Implemented in `build_ass` (`src/bot_part3.py`) as per-profile
  callout fields; other profiles keep the old gold-text callout.
- Aliases: `relationship-stories`, `relationshipstories`,
  `relationship`, `it-happened-to-me`, `ithappenedtome`,
  `it-happened`.
- Pacing/motion: same as other profiles — cuts ~2.2s, no shot > ~4s,
  Ken Burns 28%, impact shakes on twist/reveal, whip-pans,
  jump-cuts, zoom pulse on hook, music ducks under voice, SFX on
  key moments. PLUS a twist freeze: the script JSON marks the big
  twist scene with `"twist": true` (the system prompt asks Groq for
  it), and `plan_shots` gives the last shot of that scene
  `freeze_s = 0.7` — `render_shot_pil` holds its final frame still
  for the last 0.7s of the shot. The freeze replaces motion, not
  time, so the shot's duration does not change and voice/captions
  stay in sync. Other channels never get a "twist" scene, so their
  behaviour is unchanged.

## Topics
- `TOPIC_BANK["relationship-stories"]` + `topics.json`: 15 topics
  (betrayal, weddings, family drama, revenge, money secrets,
  in-laws). First topic (approved by Sahil): "My mother-in-law sold
  my $500,000 house for $50,000 while I was on my honeymoon" — in
  the bank, NOT marked used anywhere (no used_topics.json exists
  yet locally; the GitHub cache starts empty too).
- `TOPIC_RESEARCH["relationship-stories"]`: high-stakes,
  number-led, familiar family situations; never low-stakes/boring.
- `run_github.py` self-test checks the bank has 15 topics and the
  first one is the approved topic.

## Schedule — 9 runs/day (morning batch)
- Cron UTC: `0 5,6,7,8,9,10,11,12,13 * * *`
- 05:00/06:00/07:00 UTC = Loss Leader; 08:00/09:00/10:00 UTC =
  Chat Stories; 11:00/12:00/13:00 UTC = Relationship Stories.
- Scheduled durations (`SCHEDULE_DURATIONS` in run_github.py):
  Loss Leader 30s, Chat Stories 30s, Relationship Stories **50s**
  (45–60s target). Applies to scheduled runs only; manual dispatch
  uses the DURATION_S input (default 30).
- All 9 videos ready by ~08:15 ET (13:00 UTC run finishes
  ~13:08–13:25 UTC = 08:08–08:25 ET, so ~08:15 ET typically,
  ~08:25 ET at the latest if a run is slow). First posts: Loss
  Leader 08:00 ET, It Happened To Me 09:00 / 14:00 / 20:00 ET
  (suggested). IST runs: 10:30–18:30.
- Arithmetic check: EST = UTC−5 (winter). 13:00 UTC = 08:00 EST
  start. First live GitHub run took ~8 min; estimate 15–25 min.
  13:00 + 8–25 min = 13:08–13:25 UTC = 08:08–08:25 EST. ✓
  (EDT summer = UTC−4, one hour later — cron does not follow DST.)

## Files changed
- `src/bot_part1.py` — profile, TOPIC_BANK, TOPIC_RESEARCH,
  get_profile aliases, `_synth_kokoro` profile voice,
  `generate_script` per-profile n_scenes/wpm.
- `src/bot_part3.py` — `build_ass` per-profile callout style
  (burgundy box).
- `src/bot_part2.py` — unchanged (3D-only image chain, CLIP, SFX,
  music all apply as-is).
- `topics.json` — relationship-stories (15 topics).
- `run_github.py` — 9-run hour map, SCHEDULE_DURATIONS, self-test
  (bank, profile, research, Kokoro voice, burgundy-box callout,
  workflow cron/choices, 9-run map, QC sim with relationship ASS).
- `.github/workflows/bot.yml` — cron 9 runs, manual choices include
  relationship-stories, duration hint 45–60s, header/cost comments.
- `README-GITHUB.md` — 9-run schedule table, posting times, new
  "It Happened To Me" section, topics.json counts.
- `build_single.py` / `build_notebook.py` — CONFIG channel lists +
  channel table row; both notebooks rebuilt.
- `muse_bot.py` — regenerated from parts.
- `muse-bot-single.ipynb` / `muse-quality-bot.ipynb` — rebuilt.

## Rules honoured
- NO disclaimer text anywhere (user: leave it). Verified by a
  self-test check that no "fictional/dramatized" disclaimer string
  exists in the bot source.
- NO auto-upload (manual upload only).
- Loss Leader and Chat Stories behaviour unchanged (only the hour
  map grew; their runs, prompts, voices, captions untouched).
- What IF Only stays hand-made, never on the schedule.

## Honest limits (same as before)
- Character consistency is best-effort: Perchance takes no
  reference image; repeated descriptions help but do not lock a
  face. 100% hand-made quality is not fully automatable.
- Perchance from GitHub IPs is unproven until a live run.
- Kokoro af_bella quality is unproven in a finished video (grade
  A- on paper; live sound still needs a listen).
- No live GitHub run has happened yet for this channel (no token
  to push). First live run should be a manual
  `relationship-stories` dispatch, QC'd personally before calling
  it good.

---

## UPDATE — POV RAW-FOOTAGE visual style (2026-12-08, user direction)

The 3D Pixar style above is SUPERSEDED. Sahil sent 4 viral reference
images (5.4M–6.1M views each) from @ItHappenedToMe_Stories and wants
THIS exact style for "our romantic heartbreak channel" (It Happened
To Me). The references are the spec:

- **POV / first-person "raw footage"**: the camera is the narrator's
  eyes — you are THERE. Examples from the refs: sitting in a police
  car at night watching an arrest; peeking from a hotel doorway at
  the stepmom + a man in the hallway; standing in an elevator
  watching movers + the stepmom on the phone; sitting in a car at
  the airport blocking the fiancé's car. Every scene is a realistic,
  cinematic, PHOTOREALISTIC POV shot (night lighting, rain, flashing
  police lights, hotel hallway, elevator mirrors, airport tarmac).
- **A hand holds a phone in the foreground showing the chat** — the
  chat is the EVIDENCE (MOM: "DO NOT OPEN THE DOOR", "ME: I gave
  them everything", "EX: MOVE YOUR CAR RIGHT NOW!!").
- **The culprit is visible in the scene** (stepmom, fiancé, movers).
- **Big bold hook text at the top** (white + yellow + red, thick
  black outline, all-caps, two-part setup + twist): "MY STEPMOM
  CHECKED INTO A LUXURY HOTEL... SO I CHECKED INTO THE ROOM ACROSS
  THE HALLWAY".
- **"Part 1 • X.XM Views • Raw Footage" pill** near the top.
- **A caption at the bottom** in white serif/italic: "She told my dad
  her flight was delayed until morning. I took the flight before
  hers."
- First-person, betrayal → twist → justice, high stakes, "Part 1"
  (multi-part, leaves the viewer wanting Part 2).
- Narrator varies by story: sometimes male, sometimes female,
  sometimes both — whichever fits the story (user-confirmed).

### What changed in code
- `src/bot_part1.py` — profile: `pov_style: True`;
  `image_style` is now "photorealistic first-person POV raw footage,
  cinematic, realistic lighting, shot on a phone camera, like a real
  recorded event"; `image_negative` now BANS illustration/cartoon/3D
  render/Pixar/anime/painting (and no longer bans photorealistic);
  `caption_margin_v` 220 → 320 (the hook block sits at the very top,
  captions start below it); `kokoro_voice_male: "am_adam"` +
  `voice_male: "en-US-ChristopherNeural"` (narrator voices).
  System prompt rewritten for the POV style (rules 1–12: two-part
  hook, Part 1, caption, narrator, POV image prompts, the phone rule).
  New `REL_JSON_SPEC` (used instead of SCRIPT_JSON_SPEC for pov
  profiles): adds `narrator`, `hook_top`, `hook_bottom`, `caption`,
  `part`, `chat_messages`, per-scene `phone` / `phone_mode`
  ("chat"|"call") / `caller`. `generate_script` normalizes all of
  them (narrator defaults female, part defaults "Part 1",
  hook_top/hook_bottom fall back to the title/hook line, phone_mode
  coerced to chat/call). New `_edge_voice(prof, script)` helper —
  Edge TTS now uses the narrator's voice too (all three Edge call
  sites in `synth_voice`/`_synth_per_scene` use it).
  `_synth_kokoro` picks `kokoro_voice_male` when the script's
  narrator is male, else `kokoro_voice`, and logs the pick.
- `src/bot_part3.py` — phone overlay: `_render_phone_image()`
  (PIL, 430×780 RGBA — chat mode with light iMessage-style bubbles,
  ME blue on the right, others grey on the left with sender names;
  call mode with dark incoming-call screen, caller name, avatar
  initial, red Decline / green Accept) + `_pov_phone_images()` +
  paste in `render_shot_pil` (fixed in frame, gentle hold bob,
  bottom-right, clear of captions and the caption). `run_bot`
  attaches the overlay ONLY to scenes flagged `"phone": true`
  (chat or call mode); if the model flagged none, defaults to
  scene 0 + the twist scene; NEVER the last scene (the caption sits
  at the bottom there). Hook + Caption ASS overlays in `build_ass`
  (pov only): Hook style (Anton 56, white setup / gold twist, top,
  first ~3.5s, + "Part 1 • Raw Footage" pill line) and Caption style
  (DejaVu Serif italic 44, bottom, last scene). `captions_fit_ass`
  now also measures Hook/Caption lines (split on \N, serif font for
  Caption). `write_upload_pack` says "photorealistic POV raw-footage
  style visuals" for pov profiles.
- `run_github.py` — self-test §12 (POV raw-footage): static checks
  for the profile/spec/voice/phone/hook-caption wiring + functional
  checks (phone chat + call overlays render 430×780 RGBA; a fake
  POV script builds an ASS containing Hook + Caption + Part 1 pill
  and `captions_fit_ass` passes).
- `topics.json` — UNCHANGED (15 topics, first is still the
  approved mother-in-law house-sale topic).
- `muse_bot.py` + both notebooks — rebuilt.

### The phone rule (user direction, locked)
The phone is a STORYTELLING DEVICE, never decoration. It appears
ONLY when it DOES something in the scene:
1. The narrator RECORDS on it (the phone IS the recording device —
   the "Raw Footage" feel, filming the culprit/scene).
2. The narrator LOOKS at it (checking a message, reading the chat,
   seeing the evidence).
3. A CALL comes in (incoming call scene — the phone rings, the
   narrator sees who is calling).
4. Anything else relevant (a document/photo/receipt on the phone, a
   notification, etc.).
Pure ACTION scenes (culprit, confrontation, location) get NO phone —
just the POV shot. The generated scene image itself must NEVER
contain a phone (the system prompt forbids it) — the video
composites the phone overlay. The overlay is the evidence device.

### Burgundy + gold — where they survive
The scenes are realistic (no burgundy/gold palette in the images).
Burgundy + gold survive ONLY in the title/hook text (gold twist
line), the captions (white words, gold emphasis) and the burgundy-box
callouts. The channel branding is carried by the text, not the
scenes.

### Honest limits (POV update)
- The phone overlay is a DRAWN phone (PIL bubbles / call screen),
  not a photo of a hand holding a phone — it reads clearly and
  matches the refs' chat, but it is not a photorealistic hand.
- POV photorealism depends on the image model: FLUX.1-schnell via
  the Gradio Space is the current source; if a prompt trips the
  content filter, the Fix-6 sanitized retry runs, then the generic
  prompt. A fully photorealistic culprit face is best-effort (AI
  faces vary); the POV framing + lighting carry the "real footage"
  feel more than any single face.
- The hook/caption overlays are BURNED text (ASS), not part of the
  generated image — they always render, even if an image is weak.
- Narrator-voice selection is proven only in code (static +
  smoke test): a live run with a male-narrator script is still
  needed to hear am_adam narrate a full Short.
- No live GitHub run has used the POV style yet — first live run
  after push must be QC'd personally (hook text, caption, phone
  overlay, photorealistic scenes) before calling it good.
