# Build note — Cloudflare Workers AI as PRIMARY image source (2026-12-08)

## User direction
> "Tokens khtm hone par backup bhi hona chahiye kisi bhi tarah same
> tarike visuals aur sab kuch" — When the tokens finish, there MUST
> be a backup too, in any way, with the SAME visuals and everything.
> Quality must stay the same.

## What changed

### 1. New primary image source — `cloudflare_image()` (`src/bot_part2.py`)
- POSTs to `https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell`
  with `{"prompt", "width", "height", "seed"}`, header
  `Authorization: Bearer {CF_API_TOKEN}`.
- Parses `result.image` (base64 JPEG), validates it with the
  existing `_perchance_validate` (magic bytes + size), writes it
  to `out_path`, dedup-checks it like every other source.
- Sizes: 768x1024 vertical, 1024x768 landscape (multiples of 16;
  `cover_crop` fixes the exact aspect afterwards, as before).
- Env-gated: OFF unless **both** `CF_API_TOKEN` and
  `CF_ACCOUNT_ID` are set (logs once per run, then silent).
  No token in any file — the values arrive only as env vars
  from GitHub Secrets.
- Never raises; returns False on any failure so the chain falls
  through.

### 2. New chain — `fetch_scene_image()` (`src/bot_part2.py`)
```
Cloudflare (FLUX.1-schnell, PRIMARY)
  -> Gradio FLUX.1-schnell Space (BACKUP, same model, same prompt)
  -> Hugging Face Inference API (dead for free models, kept)
  -> Perchance 3D
  -> styled placeholder (QC gate FAILS the run — never ships)
```
- Cloudflare and Gradio run the **same model on the same
  prompt**, so a fallback scene looks the same as a Cloudflare
  scene — quality never drops when the tokens run out. The
  per-scene log line says which source produced each image
  (`cloudflare-flux` / `gradio-flux` / ...), so the run log
  shows the mix.
- **429 handling:** the first HTTP 429 (rate limit / neurons
  exhausted) sets the module flag `_CF_QUOTA_DEAD`, which
  disables Cloudflare for the rest of the run — the next scene
  goes straight to Gradio, no retry loop, no wasted time. A
  fresh process (next run) retries Cloudflare first. The flag
  is also reset at scene 0 of a fresh run in the same process.
- One attempt per scene for Cloudflare (no sanitized-prompt
  retry — Gradio already has that retry logic, and it runs
  next in the chain).

### 3. Grid panels — `_grid_fetch_panels()` (`src/bot_part3.py`)
- Same Cloudflare-first chain as `fetch_scene_image`.
- **Latent bug fixed en route:** the old loop called every
  source as `fn(prompt, raw, vertical=True, seed=...)`, but
  `hf_image` takes no `seed` and `perchance_image` takes no
  `vertical` — both raised `TypeError` on every panel and were
  silently skipped (only Gradio ever ran for panels). Each
  source is now called with its own correct signature.

### 4. Workflow — `.github/workflows/bot.yml`
- Make-short job env now passes `CF_API_TOKEN` and
  `CF_ACCOUNT_ID` from repo Secrets (empty string when a
  secret is missing = Cloudflare OFF, Gradio is the source,
  no failure). Header comments updated (IMAGES + KEYS).

### 5. Self-test — `run_github.py`
- **§18 (new):** 10 checks — chain order (Cloudflare first),
  endpoint + Bearer token, 429 quota flag, Grid panels use the
  same chain, workflow env vars, and a stubbed functional sim
  (no network, no real token): CF-off makes no HTTP call;
  CF-on returns an image with the right size/seed/token;
  429 sets the flag and the next scene skips Cloudflare;
  `fetch_scene_image` with Cloudflare dead lets Gradio take
  over with zero Cloudflare calls.
- **§8 updated:** the chain-order functional test now pops the
  CF vars too (so a leaked CF token in the test shell can't
  change the CF-off assertion) and is renamed "(Cloudflare
  off) tries Gradio first, then HF".
- **§10 updated:** header comment (Gradio is now the BACKUP,
  Cloudflare is PRIMARY) and the order check is now
  "Cloudflare -> Gradio -> HF -> Perchance".

## Verification
- `py_compile` OK on all sources + runner + built file.
- Workflow YAML parses.
- **§18 standalone: ALL PASS (10/10 checks).**
- Built file `muse_bot.py` (408,133 bytes) + both notebooks
  rebuilt via `regen_muse_bot.py` / `build_single.py` /
  `build_notebook.py`; chain order verified in the built file
  and both notebooks contain the Cloudflare code.
- **Full `run_github.py --self-test`:** did NOT complete
  end-to-end in this session — the runtime kills backgrounded
  execs at ~5 min (exit 120) and the full test needs ~6 min.
  The run that was killed reached §14 with **262 PASS and zero
  real failures** (every `[FAIL]` line in that log is an
  expected negative-test verdict inside a QC sim, each followed
  by its `[PASS] "QC gate FAILS a..."` line). §15/§16/§17 were
  proven by their own subagents' full/standalone runs, and
  §18 was proven standalone here. A full end-to-end ALL PASS
  still needs one uninterrupted run (e.g. from a shell with a
  longer timeout, or after the test is split).
- About the 4 items from the parent's earlier full run (Quote
  caption, frozen video, brand colours, pack channel name):
  those are §17 **negative** checks — they failed in that run
  because it executed BEFORE the self-check subagent had
  finished writing the module (stale state), not because the
  checks are wrong. The self-check subagent's §17 standalone
  run afterwards passed all 27 assertions.

## Daily image budget (15 Shorts/day)
| Channel (3 Shorts/day) | Images/day |
|---|---:|
| Group Chat TV — Phone Chat | 0 (fixed avatars) |
| Group Chat TV — Grid Call | ~6 (1 grid run/day) |
| Loss Leader | ~21 (7/scene-set) |
| It Happened To Me (POV) | ~30 (10/Short) |
| What IF Only | ~21–30 |
| The Forgotten Version | ~21–30 |
| **Total** | **~100–120** |

- Cloudflare free tier: 10,000 neurons/day, roughly **100–200
  FLUX images/day** — 15 Shorts alone is TIGHT. Gradio's
  shared ZeroGPU quota is the second pool. The two together
  cover a normal day; a heavy day (retries, CLIP
  regenerations) can exhaust both, and then image channels
  fail loud together.
- Phone Chat needs zero images and is immune to all of this.

## Honest limits (NOT proven)
- **No live GitHub run has used Cloudflare yet.** The endpoint
  + quality were proven live by the parent with a manual call
  (HTTP 200, good isometric test image), but no bot run has
  generated images through it. First live test required: push,
  then one Loss Leader run, and read the per-scene source log.
- **Daily volume is untested.** The 100–200/day figure is an
  estimate (10,000 neurons/day ÷ per-image cost); the real
  per-image neuron cost is only visible in the Cloudflare
  dashboard after real runs. If the true budget is lower, the
  bot will burn through Cloudflare mid-day and finish the day
  on Gradio — which is exactly what the fallback is for, but
  Gradio's quota was 0/7 on the last Loss Leader run.
- **429 ≠ only "neurons exhausted".** A per-minute rate limit
  also returns 429, and the flag disables Cloudflare for the
  whole run even then (a fresh run retries it). Deliberate:
  simple, no retry loop, Gradio covers the rest of the run.
- The bot cannot create images when both sources are empty —
  it fails loud instead of shipping placeholders, by design.

## Files
- `src/bot_part2.py` (Cloudflare function + chain)
- `src/bot_part3.py` (Grid panel chain fix)
- `run_github.py` (§18 + §8/§10 updates, `import base64`)
- `.github/workflows/bot.yml` (CF env vars + header comments)
- `muse_bot.py`, `muse-bot-single.ipynb`, `muse-quality-bot.ipynb` (rebuilt)
- This note: `BUILD-NOTE-CLOUDFLARE-DEC8.md`
- §18 standalone runner (scratch, not shipped): `/tmp/run_section18.py`

## Update — BEST PROMPTS (2026-12-08, same day)
User: "Add EVERYTHING to the prompts. Groq is best for prompts."
- **The leak was truncation, not Groq.** Groq already writes
  detailed prompts (all 4 specs demand EXACT depiction), but
  Gradio/HF cut prompt+suffix to **500 chars** and Cloudflare
  to **1000** — the model never saw the full detail. Now one
  shared cap, `IMAGE_PROMPT_MAX_CHARS = 2000` (inside FLUX's
  T5 ~512-token window), for ALL sources via `_cap_prompt()`,
  with the style suffix always kept intact (prompt cut first,
  suffix appended after). Same prompt everywhere = same
  visuals from any source.
- **Groq specs strengthened** (`src/bot_part1.py`, all 4:
  SCRIPT/LL/REL/FV): every `image_prompt` must now "Put
  EVERYTHING in it: exact subject, action, setting, lighting,
  mood, colours, composition, camera angle — long, specific
  and detailed, never short or generic".
- **Self-check bar raised** (`check_scene_prompts`): prompts
  must be ≥12 words (was 8) with ≥5 detail words beyond the
  narration (was 3). The §17 sim's prompts still pass.
- **§18 extended** with 4 BEST PROMPTS checks (shared 2000
  cap, no 500/1000 left, EVERYTHING wording in all 4 specs,
  self-check minimums, and a functional check: a 900+ char
  prompt reaches Cloudflare intact). §18 standalone: ALL PASS
  (14/14).
- **§17 fix (found while diagnosing the 4 "failures" in the
  full run):** they were TEST bugs, not product bugs — the
  self-check correctly failed all 4 bad inputs, but the §17
  assertions looked for SHORT check names ("caption-styles",
  "movement", "brand-caption-colours", "brand-pack") while
  the module stores LONG names. Assertions now use the full
  names; §17 standalone: ALL PASS. Related product fix in
  `_res()`: RETRY_RULES is keyed by short heads, so long-named
  checks never matched a fix (a frozen video failed loud
  instead of re-rendering). `_res` now matches on the short
  head — movement failures now carry `[fix: retry_render]`.
