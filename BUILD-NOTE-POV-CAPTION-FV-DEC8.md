# Build Note — POV Caption Rename + Forgotten Version POV + Handheld Motion (2026-12-08)

## What the user asked (his words, paraphrased)

1. **"Quote nhi h caption h wo" (twice)** — the bottom text in the
   POV references is a CAPTION, not a "quote". Rename it everywhere.
2. **It Happened To Me = the 4 POV references EXACTLY** — stepmom
   hotel (5.8M), stepmom movers/elevator (4.9M), fiancé trust fund /
   airport (6.1M), family arrested / police car (5.4M). Two-part
   contradictory banger hook, "Part 1 • Raw Footage" pill, phone
   overlay with the evidence, caption at the bottom. **NOT stills —
   it must look like real footage recorded from POV.**
3. **Forgotten Version = the fairy-tree reference EXACTLY** (7.4M)
   plus 5 more references he sent the same day: underwater stone
   coffin (7.1M), sealed cavern (8.4M), fairy-fort radar (5.1M),
   Medusa scrolls (5.3M), faeries book (4.8M). Same structure:
   two-part hook + "Part 1 • [label]" pill + caption. The format is
   ARCHAEOLOGICAL DISCOVERY — explorers finding hidden/sealed/
   covered-up things.
4. **Universal rule, all channels**: every video ends with a tease
   for the NEXT video, so people subscribe. The tease must be SPOKEN
   (voice) AND shown (text), never text-only silence at the end.

## Changes

### 1. `quote` → `caption` EVERYWHERE (src/bot_part1.py, src/bot_part3.py, run_github.py, build notes)

- `REL_JSON_SPEC` / `FV_JSON_SPEC`: field is now `"caption"`.
- `generate_script`: normalizes `script["caption"]` (accepts an old
  `"quote"` key from the model as a fallback, then drops it).
- `build_ass` / `build_overlays_ass`: ASS style renamed `Quote` →
  `Caption`; `captions_fit_ass` measures the `Caption` style with
  the serif font.
- Self-test §12 updated to the new names; §15 adds a rename sweep
  (`"quote":` / `script["quote"]` / `Style: Quote` must be absent).
- Build notes `BUILD-NOTE-RELATIONSHIP-STORIES.md` and
  `BUILD-NOTE-LONGFORM.md` renamed too.
- Left alone on purpose: the Loss Leader fact-check rule "NEVER
  fabricate numbers, quotes or facts" (a different word — it means
  invented quotations, not the POV field) and `shlex.quote` (stdlib).

### 2. Forgotten Version → photorealistic dark-creepy POV (src/bot_part1.py)

- `image_style`: dark classical oil painting / museum art → 
  "photorealistic dark creepy first-person POV raw footage ...
  underground, stone walls, tree roots, chained iron cage,
  flashlight beam, dark, atmospheric, chilling".
- `image_negative`: no longer bans "photorealistic, photo"; bans
  illustration / cartoon / 3D render / Pixar / anime / painting /
  drawing / CGI.
- `system_prompt` rewritten to the fairy-tree format + the 5
  definitive style references (underwater coffin, sealed cavern,
  fairy-fort radar, Medusa scrolls, faeries book) with their exact
  hooks, pill labels and captions. Topics: Irish folklore (fairy
  trees/forts, Tuatha Dé Danann), Greek mythology (Medusa), ancient
  sacrifices, sealed caverns, underwater archaeology, lost texts,
  government cover-ups. Every video is a DISCOVERY.
- New `longform_structure`: chapters, two-part hook, "Part 1 •
  Uncensored Evidence", caption at the bottom of the last scene,
  debate + tease SPOKEN.
- New `FV_JSON_SPEC` (hook_top / hook_bottom / caption / part /
  pill + scenes; NO narrator, NO phone, NO chat messages) and a
  `pov_hook: True` flag. `generate_script` picks the FV spec for
  `pov_hook` profiles in Shorts AND long-form.
- `build_overlays_ass` (Forgotten Version, no burned captions) now
  draws the Hook block + bottom Caption + Tease overlay (gold serif,
  last scene) when `pov_hook` is set. `build_ass` also handles
  `pov_hook` if the profile ever uses burned captions.

### 3. Per-script pill label (src/bot_part1.py, src/bot_part3.py)

- The pill label VARIES per video in the references ("The Unseen
  Evidence" / "Sealed Folklore" / "Irish Folklore Cover-up" /
  "The Lost Text" / "Irish History" / "Uncensored Evidence"), so it
  is now a script field: FV spec has `"pill"`, normalized to 40
  chars, and both render paths use
  `script.get("pill") or prof.get("pov_pill") or <default>`.
  Relationship default stays "Raw Footage"; Forgotten Version
  default stays "Uncensored Evidence".

### 4. Handheld motion — real footage, not stills (src/bot_part3.py)

- `plan_shots` sets `"handheld": True` on EVERY shot for POV
  profiles (`pov_style` or `pov_hook`).
- `render_shot_pil` (Shorts): 36% zoom base for handheld shots
  (was 28%) + continuous handheld wobble — smooth breathing drift
  (sines at different periods) + tiny per-frame micro-jitter,
  deterministic (seeded rng). Every frame sits in a slightly
  different place even when the Ken Burns zoom is slow.
- `render_shot` (zoompan, long-form path): 16% zoom when slow +
  handheld (was 8%) + sinusoidal wobble on the window
  (±4px x / ±3px y, ~1.5s period).
- Forgotten Version long-form motions: `MOTIONS_FV_POV`
  (zin/zout/panl/panr) instead of the calm FV set.
- The phone overlay bob (±3px) already existed; unchanged.

### 5. Contradictory banger hook + spoken tease (src/bot_part1.py)

- HOOK_FORMULA is now appended to the Shorts user prompt for POV
  profiles too (it was long-form only before).
- Relationship rule 1 and the Forgotten Version prompt now say
  CONTRADICTORY explicitly: the twist CONTRADICTS the setup, the
  opposite of what you'd expect ("MY STEPMOM CHECKED INTO A LUXURY
  HOTEL... SO I CHECKED INTO THE ROOM ACROSS THE HALLWAY" /
  "MY FIANCE TRIED TO FLEE... BUT I BLOCKED HIS CAR").
- Both POV specs say the debate + tease MUST be spoken in the last
  scene's narration (voice), never text-only. The same wording is
  now in the Shorts and long-form user prompts. The tease is also
  SHOWN: karaoke captions carry it in Shorts; the Forgotten
  Version overlays render it as a gold-serif Tease event in the
  last scene.

### 6. Forgotten Version topic bank (src/bot_part1.py)

- 10 discovery topics added at the top of the bank (the 5 reference
  topics first, then fairy-tree/government-refusal/lost-text/
  Tuatha Dé Danann/sealed-carvings/underwater-burial angles).
- `TOPIC_RESEARCH["the-forgotten-version"]` updated: creatures AND
  archaeological discoveries; Short-format rediscovery angles are
  fine, long-form Fairies/Jinn/Baba Yaga are still excluded
  (already done).

## Verification

- `py_compile` OK on all 4 files.
- `regen_muse_bot.py` + `build_notebook.py` + `build_single.py`:
  `muse_bot.py` 330,555 bytes; both notebooks rebuilt and verified
  to contain FV_JSON_SPEC / pov_hook / handheld / pill and no old
  `Style: Quote`.
- `run_github.py --self-test`: **ALL PASS** (exit 0, 281 PASS lines,
  15 sections; the 16 `[FAIL]` lines in the log are the QC-gate
  simulation's *expected* verdicts on deliberately-bad test videos —
  frozen/silent, jammed captions, placeholders, a 7.7s stub — which
  the gate correctly rejects). New §15 covers the FV POV profile,
  the 5 references, the pill field, the caption rename sweep, the
  contradictory hook, the spoken tease, plan_shots handheld flags,
  a functional PIL handheld render (frames 0.4s apart differ by
  35.2), a functional zoompan handheld render, and a functional FV
  overlays ASS with a per-script "Sealed Folklore" pill.

## Honest limits (NOT proven)

- **No live run has proven the POV style or the Forgotten Version
  dark-creepy style yet.** The POV profile was pushed earlier today
  but its first live run (48036298941) checked out code BEFORE the
  POV push and failed on Gradio quota (2/10 images). The FV style
  has never run live at all.
- **Gradio ZeroGPU quota is exhausted** (0/7 on the last Loss
  Leader run, 2/10 on the last Relationship run). The image channels
  need a new source before any of this can be proven live.
  Cloudflare Workers AI is the lead (needs the user's free
  Cloudflare account + API token).
- **"Real footage" is still stills + motion.** The bot cannot shoot
  real video; the handheld wobble + 36% zoom + whip-pans +
  jump-cuts are the closest it gets. Whether it reads as footage
  (not a slideshow) must be judged by watching a real output.
- **The Forgotten Version profile in this repo is still 1920×1080
  landscape.** The user's references are vertical Shorts. The
  hook/caption/tease rendering is dimension-agnostic (sizes scale
  by frame width), but the vertical-vs-landscape question for FV
  long-form needs confirming when the parent pushes to the
  long-form repo — do NOT claim it is vertical.
- **Per-script pill depends on Groq returning it.** If the model
  omits "pill", the profile default is used ("Uncensored
  Evidence" for FV, "Raw Footage" for Relationship) — never a
  blank pill.
- The phone overlay is a drawn PIL phone, not a photorealistic
  hand holding a phone. Photorealism depends on FLUX.1-schnell
  through the Gradio Space; content-filter retry may alter prompts.
