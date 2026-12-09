# muse-bot — Fix Report (Dec 9, 2026)

Working repo: `/data/user/0/ai.antigem/files/home/projects/muse-bot`

Status: Pre-Fix 1 + Problem A + Problem B + Problem C are implemented and the full self-test passed after each. Nothing has been pushed to GitHub.

---

## 1. Summary

| Fix | Area | Files | Full self-test |
|---|---|---|---|
| Pre-Fix 1 | Font paths (blocked the self-test) | `src/bot_part3.py` | ALL PASS (baseline) |
| Problem A | Deepgram voiceover was flat / zero energy | `src/bot_part1.py` | ALL PASS |
| Problem B | Repetitive visuals, too many detail crops, possible black crops | `src/bot_part3.py`, `src/bot_part2.py` | ALL PASS |
| Problem C | Doctor Doom missing the green hood | `src/bot_part2.py`, `src/bot_part1.py` | ALL PASS |

The built artefacts were regenerated after every change:

```bash
python3 regen_muse_bot.py
python3 build_notebook.py
python3 build_single.py
```

`muse_bot.py`, `muse-quality-bot.ipynb` and `muse-bot-single.ipynb` are all in sync with `src/`.

---

## 2. Pre-Fix 1 — Font paths

**File:** `src/bot_part3.py`

**Problem:** The caption/thumbnail code hardcoded font paths (`~/.fonts/Anton-Regular.ttf`, `/usr/share/fonts/truetype/dejavu/...`). On this machine and on some runner images those paths do not exist, so the self-test could not render.

**Change:**
- Added `_find_font(*candidates)` which returns the first existing path.
- Added `_TERMUX_TTF` (`$PREFIX/share/fonts/TTF`) as an additional candidate location.
- `_cap_font()` and `_serif_font()` now try every candidate and only fall back to `ImageFont.load_default()` if none exists.

**Result:** baseline `python3 run_github.py --self-test` → `SELF-TEST: ALL PASS`.

---

## 3. Problem A — Deepgram voiceover is FLAT / ZERO ENERGY

**File:** `src/bot_part1.py`

**Problem:** Aura-2 (`aura-2-zeus-en` etc.) was called per scene but every scene used the same tempo. The delivery sounded robotic and monotone.

**Change (model + API call unchanged):**
- Added constants:
  - `DEEPGRAM_HOOK_SPEED = 1.08`
  - `DEEPGRAM_HOOK_GAIN_DB = 3.0`
  - `DEEPGRAM_TWIST_SPEED = 0.92`
  - `DEEPGRAM_LAST_SPEED = 1.05`
- Added `_deepgram_scene_energy(i, sc, n_scenes)`:
  - scene 0 (hook) → `1.08x`, `+3 dB`
  - scene with `twist: true` → `0.92x`, `0 dB`
  - last scene → `1.05x`, `0 dB`
  - all other scenes → `1.0x`, `0 dB`
- In `_synth_deepgram()`, after each scene MP3 is downloaded it is run through:
  - `ffmpeg -filter:a "atempo=<speed>,volume=<gain>dB"`
  - converted to 24 kHz mono PCM WAV before concat, so there are no sample-rate jumps or clicks at scene joins.
- Added `_audio_mean_db(path)` using ffmpeg `volumedetect` and a per-run verification log:
  - overall mean dB (target ≥ −25 dB), hook dB vs. rest of the voice
  - warns if the voice is too quiet or the hook is not louder than the rest.

**Self-test checks added (`run_github.py`):**
- `Deepgram per-scene energy (Problem A): hook 1.08x +3 dB, twist 0.92x, last 1.05x, normal 1.0x`
- `Deepgram energy applied with ffmpeg atempo + volume (model/API unchanged)`

**Result:** `SELF-TEST: ALL PASS`.

**Not verified here:** actual loudness/pitch of real Deepgram audio — needs `DEEPGRAM_API_KEY` on a live GitHub run.

---

## 4. Problem B — Repetitive visuals / no wide shots / black detail crop

**Files:** `src/bot_part3.py`, `src/bot_part2.py`

**Problems addressed:**
1. Every scene's first shot must be the full wide establishing image.
2. Detail crops: max 1 per scene, only on later shots.
3. A detail crop must never be mostly black.

**Changes:**
- `plan_shots()` (Shorts): `detail=(chunk_idx % 2 == 1)` → `detail=(chunk_idx == 1)`.
  - Shot 1 of every scene is full wide; only shot 2 can be a detail crop; shots 3+ stay full.
- `plan_shots()` (long-form): `detail=(ci % 2 == 1)` → `detail=(ci == 1)`.
  - Same rule for long scenes split into multiple shots.
- `detail_crop()` in `bot_part2.py`:
  - Added `region="auto"` mode.
  - Scores top / bottom / left / right / centre candidate windows by mean luminance and keeps the **brightest** one.
  - Removes the old index-based region choice that could land on a dark corner.
- `fetch_scene_image()` now calls `detail_crop(..., region="auto")`.

**Self-test checks added (`run_github.py`):**
- `Problem B: detail crop only on shot 2 (max 1/scene, first shot always full wide)`
- `Problem B: detail crop avoids the black region (auto picks the bright window)` — synthetic image with a black half; measured output mean luminance **127**.

**Result:** `SELF-TEST: ALL PASS`.

**Not verified here:** the crop behaviour on real generated scene images — needs a live run.

---

## 5. Problem C — Doctor Doom has NO GREEN HOOD

**Files:** `src/bot_part2.py`, `src/bot_part1.py`

**Problem:** The metal mask was fixed, but the green hood was missing in every frame.

**Change:**
- `clean_image_prompt()` (part 2) now appends the hood/cloak/armour as part of the **character description**, not just a style suffix:
  - "iconic Doctor Doom ALWAYS wears his GREEN HOOD and GREEN CLOAK over silver armour"
  - green hood pulled over the head, long green cloak over silver-armoured shoulders
  - locked mask wording retained: angular gunmetal-silver steel faceplate, riveted, menacing, metallic shine, glowing green eyes in narrow eye slits
  - still explicitly NOT a white face, NOT smooth skin, NOT a mannequin, no mouth/teeth/lips
- `PROFILES["what-if-only"]["system_prompt"]` rule 7 updated:
  - removed the old “Smooth featureless silver mask” instruction
  - now tells the script model Doom always wears the green hood + green cloak over silver armour and to put that in every Doom image prompt.

**Self-test checks added (`run_github.py`):**
- `Problem C: Doom prompt always has green hood + green cloak + silver armour`
- `Problem C: Doom mask wording unchanged (locked metal faceplate, not a white face)`
- `Problem C: script prompt describes the green hood + cloak (not the old featureless mask)`

**Result:** `SELF-TEST: ALL PASS`.

**Not verified here:** the hood actually appearing in generated images — needs a live GitHub run with image generation.

---

## 6. `git diff --stat`

Exact output at the time of this report:

```
 muse-bot-single.ipynb  | 2952 ++++++++++++++++++++++++++++++++++++++++--------
 muse-quality-bot.ipynb |  226 +++-
 muse_bot.py            |  226 +++-
 run_github.py          |  104 +-
 src/bot_part1.py       |   92 +-
 src/bot_part2.py       |   59 +-
 src/bot_part3.py       |   75 +-
 7 files changed, 3135 insertions(+), 599 deletions(-)
```

`git status --short`:

```
 M muse-bot-single.ipynb
 M muse-quality-bot.ipynb
 M muse_bot.py
 M run_github.py
 M src/bot_part1.py
 M src/bot_part2.py
 M src/bot_part3.py
```

The diff also contains pre-existing uncommitted work from before this session:

- the font-path fix (Pre-Fix 1)
- a local `OUT` override in `run_github.py`’s self-test so it can run on this machine
- one earlier image-prompt wording change in `src/bot_part1.py`

Nothing has been committed or pushed.

---

## 7. What still needs a live GitHub run

These cannot be proven on this machine without keys / providers:

1. **Problem A:** Deepgram Aura-2 audio loudness and pitch after the per-scene `atempo`/`volume` filters.
2. **Problem C:** the green hood actually rendering in generated Doom images.
3. **Problem B:** detail-crop selection on real scene images.
4. Any full end-to-end video QC (duration, captions, movement, music/SFX balance, thumbnail).

---

## 8. Remaining work per the brief (not done yet)

The brief asks for more than A/B/C. Still to review/improve:

- End-to-end seamless loop-back to the start of the Short.
- Pacing audit (content change every 1–1.5 s, no still > 2 s).
- Caption position variety and never covering faces.
- Music/SFX mix polish; SFX variety.
- Thumbnail quality pass (character big/clear/full, no black spaces, middle-safe text band).
- Upload-pack completeness and consistency.
- Full end-to-end QC against §4h of the brief.

Per the latest instruction, these should now be done by batching small related changes and running **focused** checks, with **one full self-test at the very end**.
