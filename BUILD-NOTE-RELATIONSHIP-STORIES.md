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
