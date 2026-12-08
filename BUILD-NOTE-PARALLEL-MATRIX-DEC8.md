# BUILD NOTE — PARALLEL MATRIX (same repo, 9 Shorts at once) — 2026-12-08

User chose: "Same repo, parallel runs (matrix) — best!" (over separate repos per channel).
Local files only — NOT pushed to GitHub, NO runs triggered.

## What changed

### 1. `.github/workflows/bot.yml` — rewritten around a 3x3 matrix
- **ONE cron: `0 5 * * *` (05:00 UTC daily).** It fires a 3x3 matrix: 3 channels
  (Loss Leader, Chat Stories, It Happened To Me) x 3 slots = **9 Shorts, ALL made
  AT ONCE in parallel** on separate runners (public repo = 20 concurrent jobs free).
  All 9 ready by ~05:15 UTC (00:15 ET) — the whole day's batch together, before the
  first posting time. Old schedule (9 hourly crons 05:00–13:00 UTC, 9 hours spread)
  is gone.
- **Jobs:** `plan` (builds the matrix) → `make-short` (matrix, 1 or 9 runners) →
  `merge-topics` (combines used-topics history, `if: always()`).
- **Plan job:** dynamic matrix via `fromJson(needs.plan.outputs.matrix)`.
  Schedule or channel=`all` → full 9-job matrix (durations 30/30/50, chat slot 2 =
  grid, slots 1/3 = phone, topic empty = bot researches, long_form forced "0").
  Single channel dispatch → 1 job (channel, slot 1, input duration/topic/chat_format).
  `fail-fast: false` — one channel failing never cancels the others.
- **Concurrency is PER channel+slot** (job-level `muse-bot-<channel>-<slot>`,
  `cancel-in-progress: false`). The old global `muse-bot` group serialised
  everything (1 run at a time) — removed. Only an exact duplicate (same channel +
  same slot, e.g. a manual re-run while the scheduled one runs) queues.
- **Artifacts are per channel+slot:** `bot-output-<run_number>-<channel>-slot<slot>`
  (30-day retention) — parallel jobs never overwrite each other.
- **Manual dispatch kept:** channel choice now includes `all` (full 9-job matrix)
  plus the 5 single channels; topic/duration/long_form/chat_format inputs unchanged.

### 2. Topic history — no collisions between parallel jobs
- Each matrix job RESTORES the shared `used_topics.json` **read-only**
  (`actions/cache/restore`, never save). Last-write-wins would have lost 8 of 9
  topics per day.
- **Slot-aware pick** (`_slot_pick` in `src/bot_part1.py`, 3 call sites in
  `pick_topic_auto`): with SLOT=1/2/3, each slot picks a DIFFERENT index from the
  same Groq candidate list, so the 3 same-channel jobs never pick the same topic.
  Without SLOT (local/Colab/single run) it is a plain random choice.
- Each job writes its own per-job copy (`output/used_topics-<channel>-<slot>.json`,
  on success only — a failed run's topic was never published, so it stays
  available) which rides along in its artifact.
- **`merge-topics` job** downloads all 9 per-job files, merges them into the one
  shared list (dedup, cap 300/channel) and saves it to the cache
  (`actions/cache/save`, key `used-topics-<run_number>`). Runs even if matrix jobs
  fail (`if: always()`); download step is `continue-on-error` so a total failure
  still re-saves the base list. If the merge job itself ever fails, the next run
  restores the previous list — a topic may repeat once, nothing else breaks.
- Merge logic verified standalone: 3 per-job files merged, dedup works, no topic lost.

### 3. `run_github.py` — matrix-aware runner (minimal changes)
- Scheduled runs take the channel from the matrix (`CHANNEL` env) via new
  `resolve_scheduled_channel()`; the UTC-hour map (`SCHEDULE_CHANNELS`) is kept
  ONLY as a fallback. New `chat_format_for_slot()` (slot 2 = grid, else phone);
  the workflow sets `CHAT_FORMAT` from the slot, the runner trusts it (legacy
  hourly alternation kept when no SLOT is set; manual input still wins).
- `SCHEDULE_DURATIONS` now lists **all 5 channels** (loss-leader 30, chat-stories
  30, relationship-stories 50, what-if-only 30, the-forgotten-version 30) so the
  matrix can schedule any of them with no code change here.
- Long-form hours (15/17/19 UTC) untouched — dormant in this repo; long-form lives
  in the separate repo.

### 4. All 5 channels are priority — extensible by one line each
- `MATRIX_CHANNELS` in the plan job is a single list of `(channel, duration)`:
  3 active lines today; What IF Only and Forgotten Version are commented lines —
  **uncomment one line to schedule a channel (15 Shorts/day then)**. No other change.
- Proven standalone: schedule with 3 channels → 9 jobs; with the 2 lines
  uncommented → 15 jobs, all 5 channels, correct durations. Single dispatch works
  for what-if-only and the-forgotten-version already.
- Quality is identical across channels by construction: same job definition, same
  90-min timeout, same QC gate, same artifact treatment, same self-check. No
  channel gets a weaker path. Per-channel quality (prompts, voices, locked styles)
  lives in the bot profiles + self-check, which apply equally.
- What IF Only stays hand-made for now; Forgotten Version is pending — they are
  NOT scheduled today, only one line away.

### 5. PERFECT + FAST — per-scene prompts are NOT shared across jobs
- Each matrix job is its own runner running its own bot process with its own
  channel/slot/topic env, and the bot's Groq script writes a specific, detailed
  `image_prompt` for EVERY scene. Nothing is shared or generic across jobs; the
  only shared file is the read-only used-topics list. (Self-test check added.)

### 6. BREAKOUT — all channels posting together
- The matrix IS the breakout enabler: all channels' Shorts are ready together at
  00:15 ET, so all channels post together. Topic selection for views lives in the
  topic bank / self-check, NOT in the workflow.

## Verification
- YAML parses; jobs = plan / make-short / merge-topics; cron `0 5 * * *`;
  fail-fast false; no global concurrency.
- Plan logic tested standalone: schedule → 9 jobs; `all` → 9 jobs (topic ignored);
  single chat-stories → 1 job (topic/duration/chat_format honoured); bad duration
  → defaults to 30; chat formats phone/grid/phone; 5-channel uncomment → 15 jobs.
- Merge logic tested standalone (see §2).
- `py_compile` OK on run_github.py, src/bot_part1.py, muse_bot.py.
- Targeted validation script (imports run_github, asserts durations, channel
  resolution for all 5, slot formats, all MATRIX_CHANNELS strings, _slot_pick in
  the built bot): **ALL OK**.
- Full self-test: **last full run before the extensibility edits: ALL PASS
  (298 PASS, exit 0)**. After the extensibility edits the full re-run FAILED
  ONLY on 3 simulation sections with `OSError: [Errno 28] No space left on device`
  — /tmp (512M tmpfs) had filled with sim scratch from earlier self-test runs
  (grid-phone-sim-* ~103M each). NOT a code failure: every code check passed
  (290 PASS lines before the disk-full sims). /tmp has been cleaned (451M free).
  **FOLLOW-UP: re-run `python3 run_github.py --self-test` once and confirm
  ALL PASS before pushing.**
- Rebuilt: `muse_bot.py` (401,991 bytes, via `regen_muse_bot.py`),
  `muse-bot-single.ipynb`, `muse-quality-bot.ipynb` (both contain `_slot_pick` +
  the self-check section). Full log: `selftest-matrix.log`.

## Two stale self-test checks updated (not matrix-caused, fixed while here)
1. §13 "workflow is Shorts-only" asserted the OLD 9-hour cron string — updated to
   the new `0 5 * * *` cron, asserting the old cron is gone and LONG_FORM now comes
   from `needs.plan.outputs.long_form`.
2. §14 "chat dispatcher" asserted the OLD fallback strings ("falling back to
   PHONE CHAT / GRID CALL / BUBBLES"). The self-check work rewrote the dispatcher
   to retry each reference format twice and FAIL LOUD instead of silently shipping
   the SCRAPPED bubbles format (live run 48058304711 proved why). The check now
   asserts the new fail-loud behaviour.

## NOT proven — honest limits
- **No live GitHub run has used the matrix yet.** First live test required: push,
  then trigger one scheduled-style run (or dispatch `all`) and watch all 9 jobs +
  the merge job before trusting the schedule.
- **Parallel runs do NOT fix the image quota.** All image jobs hit the same shared
  Gradio ZeroGPU quota — if it is empty, the image channels fail together. Phone
  Chat is quota-immune (fixed avatars, zero FLUX images) and the fastest format.
  Cloudflare Workers AI is still the best lead for a new image source (needs the
  user's free Cloudflare account + token, not yet supplied).
- **/tmp is only 512M and the self-test sims need ~400M+ of scratch.** If a
  self-test run fails with "No space left on device", clean
  `/tmp/*-sim-*` and re-run — it is a disk limit, not a bot bug.
- A same-day topic duplicate across same-channel slots is still theoretically
  possible if Groq returns different candidate lists to different jobs (the slot
  offset only guarantees different picks from the SAME list); probability is low.
- The merge job is best-effort: if it fails, topic history simply doesn't advance
  that day.
