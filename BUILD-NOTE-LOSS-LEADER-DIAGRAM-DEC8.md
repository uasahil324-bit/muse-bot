# BUILD NOTE — Loss Leader Isometric Diagrams (2026-12-08)

## What the user asked for

Loss Leader visuals must be **isometric cross-section / exploded diagrams
that EXPLAIN the business from LOW (small) to BIG (huge)** — for ANY
business topic. Two reference images (in `~/workspace/user/files/`):

1. `1000140991_29_69yj.png` — **"THE HIDDEN SUBTERRANEAN EMPIRE — THE
   SECRET 10-LEVEL BUSINESS NO ONE SEES"**: a small garage ("Smith &
   Sons — 1 Machine", $3,000 start) on the surface, and below ground 10
   levels of hidden business (factory floor, robot welding, servers /
   data centre, freight trains, vaults), with a vertical money scale on
   the right ($3,000 → $50,000 → $4.5 Million → $80 Million → $1.2
   Billion → $28 BILLION SECRET EMPIRE).
2. `1000140990_30_16vg.png` — **"EXPOSED: HOW A 15¢ BURGER BUILT A $40
   BILLION EMPIRE — THE 3 HIDDEN SYSTEMS THEY NEVER TELL YOU"**: an
   isometric exploded McDonald's (top: restaurant, middle: kitchen,
   bottom: supply chain / logistics) with callouts ($2B brand value,
   real estate 38,000 locations $30B, 12-second kitchen system, secret
   1-cent profit engine, $400M cold chain logistics).

Common style: isometric 3D, cross-section / exploded layers, a money
scale showing growth from small to huge, labelled callouts explaining
each hidden system, dark background with gold/cyan highlights, big bold
hook title. The visual itself EXPLAINS the business.

## Refinements the user added the same day

1. **BAKED-IN TEXT**: the diagram must carry ALL the text it requires —
   every label, money amount, callout, title and explanation baked INTO
   the visual. The diagram is self-explanatory; the viewer reads the
   whole business story from the image.
2. **ANIMATION**: animate the diagram wherever the bot can — layers
   building up one by one (surface → hidden levels), money numbers
   counting up, callouts popping in, arrows drawing. Whatever motion
   the bot can do, use it.
3. **FAST**: fast and snappy pacing — quick reveals, tight cuts, no
   lingering on one layer.
4. **VISUAL MATCH (general rule, applies to Loss Leader too)**: wherever
   the script needs a character, the visual MUST show that character.
   The visual must EXACTLY depict what the script says — the viewer
   understands the story from the visual alone. Script and visual must
   match line by line; if the script names a person/character, that
   character appears on screen. No generic visual that doesn't match
   the narration.

## What changed (local only — NOT pushed, no runs triggered)

### `src/bot_part1.py` — Loss Leader profile
- `image_style`: 3D GTA → **isometric 3D cross-section exploded
  diagram, photorealistic 3D render, stacked layers, vertical money
  scale, all labels / money amounts / callouts / titles baked in as
  large clear legible text, dark background with gold and cyan
  highlights, self-explanatory**. The 3D GTA style is SUPERSEDED for
  bot images (only the "Supersedes" comment still mentions GTA).
- `image_negative`: now allows photorealistic AND baked-in text
  (text/words/letters/signage/logo bans removed); still bans cartoon,
  flat illustration, blurry, low quality, deformed, watermark.
- `diagram_style: True` flag (new) + `pace_s` 2.2 → **2.0** (fast,
  snappy; quick reveals, tight cuts).
- `system_prompt` rules 13–16 rewritten: (13) isometric diagram +
  BAKED-IN TEXT, (14) LAYERS — LOW to BIG + PROGRESSIVE BUILD (each
  scene's image shows the diagram with layers revealed UP TO that
  point; the scene's money amount goes in `emphasis` so it pops),
  (15) the visual must EXPLAIN the business, (16) VISUAL MATCH.
- `longform_structure`: chapters ARE layers (LOW to BIG).
- New `LL_JSON_SPEC` (used when `diagram_style`): image prompts
  require baked-in text + progressive layer reveal + exact visual
  match; wired into `generate_script` for Shorts AND long-form.
- Shared `SCRIPT_JSON_SPEC` image_prompt now carries the VISUAL MATCH
  rule generally (any named person/character must appear in the
  image; no generic visual).
- `TOPIC_RESEARCH` loss-leader: added the small-to-huge reveal angle.
- `TOPIC_BANK` loss-leader: 3 new topics (25 total, mirrored in
  `topics.json`): "How a 15-cent burger built a $40 billion empire",
  "The tiny $3,000 garage that hid a $28 billion secret empire",
  "How a $1 item hides a billion-dollar business".

### `src/bot_part2.py`
- `clean_image_prompt`: diagram profiles SKIP the "no text" suffix and
  instead get "all labels, money amounts and callouts as large clear
  legible text baked into the diagram". Every other channel keeps the
  no-text rule. Header comment updated (LL = isometric photorealistic
  3D diagrams; other channels = 3D illustrations / POV raw footage).

### `src/bot_part3.py`
- New `MOTIONS_DIAGRAM = ["zin", "zout", "panl", "panr"]` — NO static
  "hold" shot; `plan_shots` uses it for diagram Shorts. Layer-by-layer
  BUILD comes from the scene sequence itself (each scene's image shows
  one more layer revealed) + money amounts popping in via the existing
  callout/emphasis impact-shake system + zoom pulse + whip transitions
  (TRANS_CYCLE already favours whip, 0.18s).
- `write_upload_pack`: Loss Leader packs now describe the isometric
  diagram visuals.
- Thumbnail: unchanged code path — it already uses the hook scene image
  (now an isometric diagram) + big gold Anton title, which is exactly
  the reference thumbnail style.

### `run_github.py` — self-test §16 (new) + §15 fix
- §16 checks: isometric style string, GTA gone, negative allows text,
  `diagram_style` + pace 2.0, LOW-to-BIG + both reference anchors +
  BAKED-IN TEXT + PROGRESSIVE BUILD, VISUAL MATCH rule + LL spec
  wiring, long-form layers, topic bank (25), research angle, upload
  pack, MOTIONS_DIAGRAM (no "hold"), and a functional
  `clean_image_prompt` test (diagram → baked-in text, plain → no-text).
- §15 fix: the debate+tease check now runs on the FLATTENED source.
  Root cause found during this work: profile strings are split across
  Python source lines (`"..." "..."` concatenation), so raw-source
  substring checks can never match a phrase split across lines (this
  is what broke 5 of the 6 checks in the first self-test run after the
  style change). §16 also flattens before checking.
- Also fixed `regen_muse_bot.py`: its head markers (`"# PART 1 — ..."`)
  no longer exist in `muse_bot.py`; it now splices by the real
  `"# MUSE-QUALITY BOT  |  PART N"` banners. The old script raised
  `ValueError: substring not found`.

### Rebuilt
- `muse_bot.py` (338,585 bytes) via the fixed `regen_muse_bot.py`.
- `muse-bot-single.ipynb` (4 cells) + `muse-quality-bot.ipynb`
  (8 cells) via `build_single.py` / `build_notebook.py`; both verified
  to contain `LL_JSON_SPEC`, `MOTIONS_DIAGRAM`, `diagram_style`,
  `BAKED-IN TEXT`.

## Verification
- `py_compile` OK on all parts + runner + built file.
- `python3 run_github.py --self-test`: **ALL PASS — exit 0, 290 PASS
  lines** (full log: `selftest-ll-dec8.log` in this folder). Every §15
  and §16 check passes, including the REL-spec check, debate+tease,
  the isometric image_style, GTA gone, baked-in-text negative,
  `diagram_style` + pace 2.0, LOW-to-BIG + both reference anchors +
  BAKED-IN TEXT + PROGRESSIVE BUILD, VISUAL MATCH, long-form chapters
  are layers, topic bank (25), research angle, upload pack, diagram
  motion, and the functional `clean_image_prompt` test. The [FAIL]
  lines in the log are the expected QC-gate verdicts on
  deliberately-bad test videos (frozen/silent, jammed captions,
  placeholder-only, truncated, unfaded) — each paired with a [PASS]
  "QC gate FAILS a …" line.
- Two real failures found and fixed on the way to ALL PASS:
  1. The LL spec wiring broke a pre-existing §15 check: it asserted
     the literal `"REL_JSON_SPEC if pov else SCRIPT_JSON_SPEC"`,
     but the selection chain is now `REL_JSON_SPEC if pov else
     LL_JSON_SPEC if diagram else SCRIPT_JSON_SPEC`. Updated the
     check to assert both halves of the new chain.
  2. The §16 image_style check required the exact phrase "labelled
     callouts" but the style said "labels, money amounts, callouts".
     Fixed the STYLE (not the check): it now says "labelled
     callouts" — the references do have labelled callouts, so the
     prompt is stronger for it.
- Note: `/tmp` (512M tmpfs) was 100% full during this work, which made
  an early self-test redirect produce an empty file and exit 1 — that
  was a disk-full artefact, not a bot failure. The passing run wrote
  its log to the workspace (`selftest-ll-dec8.log`) instead.

## Honest limits — NOT proven
- **No live GitHub run has used the isometric diagram style yet.**
  The first live Loss Leader run with this style is required before
  trusting it.
- **Gradio ZeroGPU quota is exhausted** (0/7 images on the last Loss
  Leader run, 2026-12-08). Image channels need a new source before
  any of this can be proven live. Best lead remains **Cloudflare
  Workers AI** (~50–200 FLUX images/day free, recurring) — needs the
  user's free Cloudflare account + API token, not yet supplied.
- **Baked-in text is best-effort**: FLUX.1-schnell renders SHORT labels
  reasonably, but long text often garbles. The prompts demand short,
  BIG labels only. If a live run shows garbled text, the fallback is
  shorter labels / fewer words per label — NOT silently re-adding a
  no-text rule (the user explicitly wants the text in the image).
- **Animation is the bot's existing motion, not true frame-by-frame**:
  layer-by-layer reveal (progressive images per scene), callout pop-in
  (emphasis words + impact shake), zoom pulse, whip cuts, Ken Burns.
  Digit-by-digit money count-up and hand-drawn arrows are NOT in the
  bot — the money amount pops in as a callout at the reveal moment
  instead. If the user wants a literal count-up, that is a new feature
  (per-frame text in the PIL renderer), not a prompt change.
- The thumbnail uses the hook scene's diagram image; whether the
  baked-in title text in that image stays legible at thumbnail size
  must be judged from a real output.
- The CLIP relevance check still runs on LL images (it scores the
  image against the narration); a diagram whose baked-in text drifts
  from the scene may score low and be skipped — watch the first live
  run's CLIP scores.
