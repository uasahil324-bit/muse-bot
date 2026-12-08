# BUILD NOTE — FULL AUDIT, 2026-12-08 (evening)

One full check of the whole bot, everything found and fixed in one go —
no more one-bug-at-a-time. The user authorized full time/resources, no
Muse credits spent on media (audit + code fixes + local simulation
self-test only).

## The headline finding (would have killed the next live run)

**The `muse_bot.py` on GitHub (commit a7d9ccc, the `wave` fix) was built
by a manual `part1 + part2 + part3 + selfcheck` concatenation, which put
the ENTIRE self-check module AFTER `RESULT = run_bot()`.** Python runs
top to bottom, so `run_bot()` would have executed before `score_topic`,
`check_scene_prompts`, `check_voice_wav`, `check_video`,
`SelfCheckError` existed — the next live run would have died with
`NameError: name 'score_topic' is not defined` at the FIRST self-check,
before doing any work. The `wave` fix itself was correct; the build
step that shipped it was broken.

**Fix:** rebuilt `muse_bot.py` with the canonical builder
`regen_muse_bot.py` (self-check spliced BETWEEN part 2 and part 3).
Verified: Part 1 (line 2) < Part 2 (2283) < SELF-CHECK (3420) <
Part 3 (4568) < `RESULT = run_bot()` (8902). Re-running regen produces
a byte-identical file (md5 f7c442090e833832bb85a2808f8f6f97).

**Guard added (§20 self-test):** the self-test now proves the built
file order + src sync + notebook sync on every run, so a manual-concat
drift can never silently ship again.

## All issues found (with file:line) and what was done

### 1. CRITICAL — built-file section order (muse_bot.py, pre-regen)
- Self-check module after `RESULT = run_bot()` (old line 7760 vs 7756).
- None of the 11 self-check names (`score_topic`,
  `pick_breakout_topic`, `check_scene_prompts`, `check_shot_pace`,
  `check_brand`, `check_voice_wav`, `check_video`, `expand_prompt`,
  `SelfCheckError`, `RETRY_RULES`, `run_with_retries`) is defined in
  parts 1–3 — verified by grep. Any live run on that file would
  NameError at the first topic check.
- FIXED by regen rebuild (above). The live run 48099947461 was
  triggered on the broken file — it will fail this way; re-run after
  the fixed file is pushed.

### 2. edge-tts unpinned — known 403 risk (requirements + notebooks)
- `requirements-github.txt`, `build_single.py:47`,
  `build_notebook.py:61` all installed unpinned `edge-tts`.
- Live research (2026-12-08): Microsoft rejects edge-tts <7.0 with
  HTTP 403 (Sec-MS-GEC v1); 7.3.0+ supports Sec-MS-GEC v2. Verticals
  v3.1.0 bumped its pin to `>=7.0,<8.0` for the same reason; 7.3.1 is
  the confirmed working floor.
- FIXED: pinned `edge-tts>=7.3.1,<8` in all three places. Validated
  with `pip install --dry-run` → resolves to edge-tts 7.4.2.
- Note: an earlier summary said "pin <6" — that was backwards. The
  working floor is >=7.3.1. Do NOT pin below 7.

### 3. Notebooks stale (muse-quality-bot.ipynb, muse-bot-single.ipynb)
- Both were built 15:08, before the prompt-fix + wave-fix pushes.
  They lacked the `wave` import, the prompt-skip/expand wiring, and
  the edge-tts pin.
- FIXED: rebuilt both with `build_notebook.py` / `build_single.py`.
  Verified: wave import present, `expand_prompt` present, self-check
  before `run_bot()`, edge-tts pin present, 9 cells / 4 cells.

### 4. regen_muse_bot.py byte-count message (cosmetic)
- Line 86 printed `len(new)` (characters) as "bytes" — understated
  the real on-disk size by ~1,160 bytes (em dashes/bullets are
  multi-byte UTF-8). This caused confusion during the audit (file
  showed 418,415 bytes vs printed 417,255).
- FIXED: prints `os.path.getsize(MB)` now. Regen output verified:
  "Regenerated ... (418415 bytes)".

### 5. `wave` import — already fixed, verified in place
- `src/bot_part3.py:7` now imports `wave` (used at lines 2104, 2122,
  2378, 2427). Present in rebuilt `muse_bot.py` (line 4573) and both
  notebooks. The §20 self-test asserts it.

## What the audit verified as CORRECT (no change needed)

- **Undefined names:** scope-aware AST audit of the combined
  `muse_bot.py` (the namespace that actually runs on GitHub) — ZERO
  undefined names, with CHANNEL/TOPIC/DURATION_S provided by
  `run_github.py`. `src/bot_selfcheck.py` — zero. All other flagged
  names (`edge_tts`, `gTTS`, `KPipeline`, `torch`, `shutil`, `gc`,
  `MotionAdapter`, `async_playwright`) are local imports inside the
  functions that use them — verified by inspection.
- **Cross-part names** (`log`, `run`, `OUT`, `TIMINGS`, `check_video`,
  `SelfCheckError` in part2/part3 standalone) resolve in the combined
  file — expected, not bugs. The self-test slices exec whole part
  files (imports included) into their sim namespaces.
- **RETRY_RULES wiring:** `_res()` matches on the short head, so
  long descriptive check names map to their fix. All fixable checks
  map; the NO-RULE checks (file-exists, dimensions, decodes-cleanly,
  brand, pill-present, debate-and-tease, etc.) are structural and
  fail loud BY DESIGN — no retry can fix a missing file.
- **Fail loud:** chat Shorts — both phone + grid retry once, then
  `RuntimeError`, never bubbles for Shorts (`bot_part3.py:3205-3236`).
  Placeholders — `no-placeholders` check fails the run
  (`bot_selfcheck.py:803-807`) and outputs are deleted. No stub
  videos (`generate_script` raises after 3 failed attempts). Zero
  bare `except:` clauses in any Python file.
- **Pre-render self-fix:** topic regen (weak → strongest bank topic),
  prompt regen + `expand_prompt` auto-expansion, voice re-synthesis,
  placeholder re-fetch, shot-pace re-plan, concat retry — all wired
  in `run_bot` (`bot_part3.py:3701-3990`). Post-mux repair pass
  handles audio/concat fixes only; render/image/voice post-mux
  failures fail loud (pre-render checks are meant to catch those).
- **Image chain:** Cloudflare FLUX.1-schnell → Gradio FLUX Space
  (`black-forest-labs-flux-1-schnell.hf.space`) → HF Inference →
  Perchance → placeholder + QC fail. No Pollinations as primary.
  Groq model `openai/gpt-oss-120b` is current; CF model
  `@cf/black-forest-labs/flux-1-schnell` is current.
- **Workflow (`.github/workflows/bot.yml`):** YAML parses; triggers
  schedule 05:00 UTC + workflow_dispatch; all 5 channel inputs;
  plan → make-short (matrix, fail-fast false, per-channel+slot
  concurrency, timeout 90 min) → merge-topics (always());
  secrets GROQ_API_KEY / HF_TOKEN / CF_API_TOKEN / CF_ACCOUNT_ID
  wired as env (empty when missing = source OFF, no crash);
  artifacts `bot-output-<run>-<channel>-slot<slot>` never collide.
- **topics.json:** valid JSON, 104 topics, all unique, no duplicates
  (24 / 25 / 28 / 12 / 15 per channel).
- **`_slot_pick`, `_load_used_topics` (missing file → {}),
  per-job used-topics write (success only), `_grid_fetch_panels`
  auto-expand guard, Forgotten Version dark-frame check** — all
  present and correct.
- **Self-test live-Groq 400s in the log are STUBBED failures** (§9b:
  groq_chat stubbed to fail, asserting generate_script raises) —
  not a live API problem.

## Self-test result (after all fixes)

`python3 run_github.py --self-test` — **EXIT 0, ALL PASS, 493 PASS
lines** (488 before + 5 new §20 checks). Full log:
`selftest-full-audit-dec8.log` in this folder. The 71 `[FAIL]` lines
in the log are expected negative-test verdicts (bad video fed to QC,
QC correctly fails it), each followed by its passing assertion.

New §20 checks (all PASS):
- built file: every self-check def defined BEFORE `RESULT = run_bot()`
- built file: wave import present
- built file: in sync with src/ in order part1 < part2 < selfcheck < part3
- notebook muse-quality-bot.ipynb: wave fix + prompt fix + self-check before run_bot
- notebook muse-bot-single.ipynb: same

## Files changed (local only — NOT pushed, no runs triggered)

- `muse_bot.py` — rebuilt via regen_muse_bot.py (self-check order fix)
- `run_github.py` — added §20 built-file order + sync self-test
- `requirements-github.txt` — edge-tts>=7.3.1,<8
- `build_single.py`, `build_notebook.py` — edge-tts pin in SETUP cells
- `regen_muse_bot.py` — accurate byte-count message
- `muse-quality-bot.ipynb`, `muse-bot-single.ipynb` — rebuilt
- `selftest-full-audit-dec8.log` — full self-test log (493 PASS)
- `BUILD-NOTE-FULL-AUDIT-DEC8.md` — this note

## Deliberately left (with reason)

- **ns14 `wave` injection in run_github.py §14** (lines ~1748-1753):
  manually injects `wave` into the sim namespace. Redundant now that
  part3 imports `wave` itself, but harmless — left alone.
- **NO-RULE structural checks** (file-exists, dimensions, brand,
  etc.): fail loud by design; adding retry rules for them would be
  wrong (re-running cannot fix a missing file).
- **Post-mux repair only handles audio/concat**: re-rendering a whole
  video for a render/image failure is not attempted — pre-render
  checks are the gate; post-mux failures fail loud. Design choice,
  not a bug.
- **Perchance as 4th image fallback**: kept. The ban is on
  Pollinations as primary; Perchance (browser) is the last fallback
  before placeholder + QC fail.
- **Other packages unpinned** (pillow, requests, numpy, gtts,
  playwright, transformers): only edge-tts had a KNOWN fragility.
  Pinning the rest risks breaking version compat for no proven gain.
- **Long-form repo (`muse-bot-longform`)**: out of scope for this
  audit — it still needs the same Cloudflare/matrix/self-check/
  prompt-fix reconciliation + secrets. Flagged, not done.

## Ready to push? YES — with one caveat

The local bot is now in a verified-good state: clean AST audit, full
self-test ALL PASS (493 lines), built file + notebooks in sync and in
the right order. **Push is safe.**

Caveat: the live run 48099947461 was triggered on the BROKEN a7d9ccc
file (self-check after run_bot) and will fail with a NameError — that
is the old file's fault, not the new one. After pushing, re-trigger
the Phone Chat test once and confirm it gets past the self-check into
rendering. The bot is NOT live-proven yet — the self-test proves the
code paths by simulation, not a real GitHub run.
