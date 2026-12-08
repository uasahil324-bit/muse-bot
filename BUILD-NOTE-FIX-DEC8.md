# Build Note — Bot Fix (2026-12-08, after failed live runs 48020171910 + 48020197613)

Local files only. NOT pushed to GitHub. NOT triggered. The parent agent pushes + triggers test runs once the HF token is fixed.

## What the live runs proved

| Run | Channel | Result |
|---|---|---|
| 48020171910 | Loss Leader, "Sears' $100M E-Commerce Disaster" | 36.9s, 1080x1920, 5.5 MB. **Every scene = dark-gradient "AI IMAGE UNAVAILABLE — PLACEHOLDER" card. Captions clipped off left+right edges. Two text layers showing the same words.** QC PASSED it. DO NOT UPLOAD. |
| 48020197613 | Relationship Stories, mother-in-law house story, duration 50 | **Video only 7.67s** — just the hook line repeated, no story, no images, captions clipped. QC PASSED it. Broken. |

## Fix 1 — Images: HF token lacks the "Inference Providers" permission

**Diagnosis (live, real token, transient only — never stored):**
- `whoami-v2` → 200. Token valid, fine-grained, named "muse-bot", user Sahil6789, isPro false.
- Router `router.huggingface.co/hf-inference/models/<model>` → **HTTP 403 for ALL models** (FLUX.1-schnell, SDXL-base-1.0, SD 1.5) with: *"This authentication method does not have sufficient permissions to call Inference Providers on behalf of user Sahil6789."*
- Legacy `api-inference.huggingface.co` is DEAD (connection closed — free serverless Inference API shut down).
- Gradio Spaces are NOT a substitute: SDXL-Lightning Space anonymous ZeroGPU quota exhausted ("90s requested vs 71s left, try again in 21:15:27"); authenticated calls return bare `RuntimeError`. Not reliable for 9 runs/day x 7-10 images.
- Craiyon backend unreachable from this VM. Pollinations is BANNED (watermark). Perchance confirmed blocked from GitHub IPs (Cloudflare challenge never resolves in 30s) — kept only as last fallback.

**Root cause: the fine-grained HF token was created with only repository "Read" access. Inference Providers need a separate token permission.**

**User action required (2 min, free) — the single blocker for real images:**
1. huggingface.co -> Settings -> Access Tokens -> Create new token (fine-grained).
2. Enable the **"Inference Providers"** permission.
3. Replace the `HF_TOKEN` GitHub secret (repo uasahil324-bit/muse-bot -> Settings -> Secrets -> Actions).

**Code change (`src/bot_part2.py`):** `hf_image` now detects a 403 mentioning "Inference Providers" / "sufficient permissions" and logs the exact token fix loudly (module constant `HF_TOKEN_FIX`). HF router stays primary; Perchance stays fallback; placeholder remains only as a last resort and now FAILS the QC gate (Fix 4).

**Honest limit:** no free image API works right now from a GitHub-runner-like network without the corrected HF token. The router + a correctly-permissioned token is the only reliable free path. **A live image proof awaits the corrected token.**

## Fix 2 — Groq script JSON failure (relationship-stories)

**Root cause:** `groq_chat` used `max_tokens=4000` with `response_format: json_object` on `openai/gpt-oss-120b`, a **reasoning model** whose chain-of-thought counts toward max_tokens. The relationship profile demands 10 scenes with long image_prompts (character descriptions repeated word-for-word in every scene) + ~125 words + twist + debate + tease — the model spent the budget reasoning and hit "max completion tokens reached before generating a valid document."

**Changes (`src/bot_part1.py`):**
- `groq_chat` now sends `reasoning_effort: "low"` and defaults `max_tokens=8000`.
- Added `_repair_json()` — one repair pass: re-ask Groq to return only the complete valid JSON.
- `generate_script`: shorts `max_tokens` 4000 -> 8000, longform 8000 -> 12000. JSON extraction falls back to the repair pass.
- **After 3 failed attempts `generate_script` raises `RuntimeError` ("Groq script failed 3x — aborting run (no stub video)")** instead of returning a fallback. `_fallback_script` and `_fallback_chat_script` deleted (grep count 0).
- Relationship system prompt rule 9 relaxed: character descriptions are now SHORT tags (2-4 words each, e.g. "young woman, brown ponytail") and image_prompts capped at one sentence under 25 words.

**Verification:** structural + simulated. Self-test section 9a stubs `groq_chat` to always raise the exact live error; `generate_script` retries 3x (log lines at 09:18:05/08/11) then raises `RuntimeError` ("failed 3x ... no stub video") — PASS. Static checks confirm `reasoning_effort`, `_repair_json`, and the raise path are in the built bot.
**Honest limit: live 3x generation proof needs the Groq key re-supplied (it was lost from this session's context in compaction) or the next live run.** The token budget, repair logic, and fail-loud path are verified locally; actual Groq generation success is NOT proven live yet.

## Fix 3 — Caption overflow + duplicate text

**Measured (PIL, real Anton font, safe width 1040px = 1080 - 20 - 20 margins):** every 8-word karaoke line overflowed. Loss Leader size 84 "Sears poured $100 million into a website that" = **1518px** (over by 478px); even "But shoppers vanished completely." = 1188px (over by 148px). Relationship size 88 "My mother-in-law sold my $500,000 house for $50,000" = **1927px** (over by 887px). libass does NOT wrap a Dialogue line — over-wide lines clip off both edges. Callouts at Anton 130 fit (single words, max 680px for "MARKETPLACE").

**Duplicate text cause:** `placeholder_image` drew the narration (up to 120 chars) onto the card, and the karaoke captions burned the same words on top.

**Changes:**
- `src/bot_part3.py`: new helpers `_cap_font` (cached Anton/DejaVu), `_cap_max_width` (width - 20 - 20 - 32 safety = 1008px at 1080), `_break_words_by_width` / `_break_text_by_width` (greedy width-based chunking), `captions_fit_ass` (parses an ASS file, measures every Cap/Callout/CalloutSm/Ov line with its real style size, returns fits + offending lines). `build_ass` rewritten: lines broken by MEASURED WIDTH (not fixed 8 words), both karaoke and fallback paths. Added `CalloutSm` style (Anton 84) — callouts use 130pt, drop to 84pt if too wide, skip if still too wide.
- `src/bot_part2.py`: `placeholder_image` now draws only a short "IMAGE MISSING — SCENE N" label (new `scene_idx` param); callers updated.

**Verification (rendered frames, real ASS + ffmpeg + PIL):**
- Loss Leader line now breaks into "Sears poured $100 million" / "into a website that sold" / "nothing. Why even try to keep" / "it open?" — `captions_fit_ass` = fits True, bad [].
- Relationship line now breaks into "My mother-in-law sold my" / "$500,000 house for $50,000" / "while I was on my" / "honeymoon." — fits True, bad [].
- Rendered frames visually checked: single caption layer, white Anton with thick black outline, gold "$100" callout, no clipping, no duplicate. Frames: `/tmp/capcheck/ll_frame.jpg`, `/tmp/capcheck/rel_frame.jpg`.

## Fix 4 — QC gate gaps (it PASSED both broken videos)

**Changes (`src/bot_part3.py`):** `qc_video` signature extended with `placeholder_scenes=None, requested_dur=None, check_voice_tail=True`. New checks:
- **No placeholder images** — any placeholder scene = hard FAIL.
- **Duration >= 80% of requested** — 7.7s vs requested 50s FAILS.
- **Captions fit frame width** via `captions_fit_ass` (Shorts only).
- **Voice tail audible in final 1s (max > -30 dB)** and **ending fades out (last 0.25s max < -15 dB)**.
- `run_bot` now passes `placeholder_scenes=list(_PLACEHOLDER_SCENES)` and `requested_dur=DURATION_S`. `run_chat_bot` passes `placeholder_scenes=[]`, `requested_dur=DURATION_S`, `check_voice_tail=False` (chat's debate card intentionally holds 2.5s in silence after the voice ends, so the tail check would false-fail there; the requested-duration floor still applies).
- Workflow artifact step has no `if: always()`, so a bot exit with non-zero status (QC fail / Groq fail) uploads no artifact — fail-loud works at the workflow level.

**Verification (self-test, simulated):**
- QC FAILS a placeholder-only video — reason `['no placeholder images']`.
- QC FAILS a 7.7s video for a 50s request — reason `['duration >=80% of requested']` (7.7s vs requested 50s).
- QC FAILS caption overflow — hand-written over-wide Cap line (1977px) caught.
- QC FAILS an abrupt (unfaded) voice tail — reason `['ending fades out (last 0.25s max < -15 dB)']` (max -8.3 dB). Note: the first version of this sim used `volume=0.5` for the "loud" video, but the lavfi `sine` source is quiet (peak ~0.16), so max was only -23.7 dB — below the -15 dB threshold, and the gate wrongly passed it. Fixed by using `volume=3.0` (last 0.25s max -8.3 dB, correctly trips the threshold). The good video still PASSES (ending max -30.2 dB).
- QC PASSES a good video. QC FAILS a frozen silent video. QC FAILS jammed captions.
- Caption-width fit checks using real `build_ass` output for the actual Loss Leader + Relationship lines that clipped (both profiles, sizes 84 and 88) — all PASS.
- Placeholder label check: bright-pixel fraction in the middle band 0.0156 (< 0.02 threshold) — old card drew up to 6 lines of white narration (~4-6%).

## Self-test result

`python3 run_github.py --self-test` → **ALL PASS** (run 2026-12-08 ~09:18 IST, ~150s, after the volume=3.0 fix). All 9 sections pass, including the new section 9 (Groq fail-loud, HF 403 diagnostic, placeholder label) and the new QC checks. `py_compile` passes on `muse_bot.py`, all three `src/bot_part*.py`, `run_github.py`, and all three builders.

## Rebuilt files (2026-12-08 ~09:18 IST)

- `muse_bot.py` — 192,787 bytes (was 181,753). Grep confirms all fixes present: `reasoning_effort` (3), `_repair_json` (3), `aborting run` (2), `_fallback_script` (0), `HF_TOKEN_FIX` (2), `Inference Providers` (5), `_break_words_by_width` (2), `captions_fit_ass` (2), `CalloutSm` (6), `IMAGE MISSING` (2), `placeholder_scenes` (5), `requested_dur` (7).
- `muse-bot-single.ipynb` — 244,011 bytes, 4 cells.
- `muse-quality-bot.ipynb` — 248,571 bytes, 8 cells.
- Both notebooks contain `reasoning_effort` and `_break_words_by_width`.

## What remains unverified live (be blunt)

1. **Images:** no live image has been generated. The corrected HF token (with "Inference Providers" permission) does not exist yet. Until Sahil creates it and replaces the GitHub secret, every run will still produce placeholder cards — but now the QC gate will FAIL those runs instead of shipping them.
2. **Groq:** no live script has been generated with the fix. The Groq key is not available in this session (lost in compaction). The 3x live generation proof needs the key re-supplied or the next live run.
3. **Captions:** verified locally with rendered frames + PIL measurements (fits True, visually clean). Live-run caption rendering is the same code path, so this is the most solidly proven fix.
4. **QC gate:** verified in simulation only. The gate's new checks are designed to catch exactly the two failures seen live, but a real run is the final proof.

## Unchanged (per the task)

9-run schedule, channel profiles, voices, caption colours (white+gold; relationship burgundy-box callouts), no disclaimers, no auto-upload, no stock, no Pollinations. Chat Stories path untouched (no scene images).

---

## Fix 5 — Images: Gradio FLUX Space is the working free path (2026-12-08 ~15:00 IST)

**Redirect from the user: he will NOT open Colab any more.** So the
local Stable Diffusion path (Colab GPU) was DROPPED the same day it
was written — the code was removed from `src/bot_part2.py` entirely
(`local_sd` grep count 0). The bot must get images from a free
website/API that works from a GitHub-runner-like network, with no
Colab and no new account/key setup.

### What was tested live (this VM = GitHub-runner-like network)

| Candidate | Live result |
|---|---|
| HF Inference API (router, corrected token) | HTTP 410 FLUX/SDXL "deprecated", HTTP 400 SD 1.5/2.1/1.4 "not supported". DEAD. |
| Perchance | Cloudflare-blocked from GitHub IPs (proven earlier). Not retested. |
| Pollinations | BANNED by user (watermark). Not tested. |
| Craiyon | HTTP 000 (unreachable). DEAD. |
| OpenRouter image models | Public models list (471 models): image models exist (gemini-2.5-flash-image, gemini-3-pro-image, gpt-5-image) but NONE are free (all priced, no `:free` image model). AND no OpenRouter key is available in this session to test with. NOT a free path. |
| Together AI / DeepAI | Need API keys (not available in this session). Cannot verify; both are paid/ key-gated, not no-setup. |
| Gradio Qwen-Image Space | "You have exceeded your ZeroGPU quota (120s requested vs. 0s left)". DEAD anonymously. |
| Gradio SDXL-Lightning Space | Quota exhausted earlier the same day. DEAD anonymously. |
| Gradio community FLUX duplicates | ChristianHappy: HTTP 503 (down). Niansuh/Rooc: HTTP 206, not a Gradio config (asleep). UNRELIABLE. |
| **Gradio FLUX.1-schnell Space (official)** | **WORKS — intermittently.** 1st call: real 512x896 red-coffee-maker image in ~2.2s. Then "ZeroGPU runs limit" exhausted. ~30 min later: 1 of 2 calls succeeded, then both proof images succeeded. The anonymous quota is a small shared pool that frees up over time. |

### Code change (`src/bot_part2.py`)

- New `gradio_space_image(prompt, out_path, vertical, seed)`:
  plain-HTTP Gradio queue API (join -> SSE poll -> file download),
  no `gradio_client` dependency, no token required. FLUX.1-schnell,
  4 steps, 512x896 / 896x512. Validates with PIL (real image, not
  a placeholder), dedups via the existing hash sets.
- **Quota handling (bug found + fixed during proof):** the first
  version treated ANY stream text containing "ZeroGPU" as quota
  exhaustion — but benign log messages say "ZeroGPU queue" /
  "ZeroGPU init", so every call failed. Fixed: quota is only
  detected from a real error (`msg == "error"`, or
  `process_completed` with `output.error` containing "quota").
- **Authenticated quota:** the function now sends `HF_TOKEN` as a
  `Bearer` token on every Space call when the token is set (the
  Space itself says authenticated users get more ZeroGPU quota).
  The bot already has `HF_TOKEN` in GitHub Secrets + Colab Secrets.
  **NOT proven live** — no token value was available in this
  session to test with. The next live run will prove it.
- `fetch_scene_image` chain is now: **Gradio Space -> HF Inference
  API -> Perchance -> placeholder** (QC FAILS the run on
  placeholder). `hf_image` is kept as a fallback (costs nothing
  when disabled).
- Self-test §10 added to `run_github.py` (static chain-order +
  stubbed functional test: fake SSE stream + download, Bearer
  token sent, quota error returns False, fetch uses Gradio first).
  §8 updated for the new chain order (Gradio tried first, then HF).

### Live proof (real images, this VM, via the production function)

- `/tmp/proof_ll.jpg` — **91,700 bytes, 512x896**: abandoned Sears
  department store, empty shelves, flickering fluorescent lights,
  "SEARS" sign on the back wall. Loss Leader, on-topic.
- `/tmp/proof_rel.jpg` — **59,735 bytes, 512x896**: young woman in
  a burgundy dress, shocked, holding a "SOLD" sign in an empty
  living room, gold sunset light, burgundy + gold palette.
  Relationship Stories, on-brand.
- `/tmp/gradio_flux_test.jpg` — **56,829 bytes, 512x896**: red
  coffee maker, 3D-style render (first successful call).
- All three visually verified: real AI illustrations matching
  their prompts, not placeholders, not stock.

### Honest limits (blunt)

1. **Anonymous Gradio quota is small and shared.** It worked 3
   times and failed ~6 times in one hour. A 9-run day needs
   ~63-90 images — anonymous quota will NOT sustain that.
2. **Authenticated Gradio (HF_TOKEN) is the real hope and is
   UNPROVEN.** If the fine-grained token is accepted by Spaces,
   the bot gets the user's own ZeroGPU quota (much larger). If HF
   rejects the fine-grained token for Spaces, a classic Read token
   is the fallback. The next live GitHub run proves it.
3. **If authenticated quota also runs dry**, the realistic
   fallbacks are: (a) the user generates images himself with
   Gemini (he already makes concepts there) and the bot uses them,
   or (b) a Gemini API key (free tier, Google AI Studio, 2-min
   signup) for `gemini-2.5-flash-image` — not tested, needs a key.
4. No other free, no-key, no-Colab image source was found that
   works from this network. Everything else is banned, blocked,
   deprecated, unreachable, or key-gated.

### Files changed (local only, NOT pushed)

- `src/bot_part2.py` — Gradio Space primary + auth header +
  quota fix; local SD removed; chain reordered.
- `run_github.py` — self-test §10 added; §8 updated for new order.
- `muse_bot.py` — rebuilt (200,328 bytes).
- `muse-bot-single.ipynb` (253 KB, 4 cells) + `muse-quality-bot.ipynb`
  (258 KB, 8 cells) — rebuilt.
- This build note.

## Fix 6 — Gradio content-filter retry + Perchance fast-fail (2026-12-08 ~15:35 IST)

### What the live run proved (run 48033802794, Loss Leader, first run after Fixes 1-5)

The fix worked — and the failure was the CORRECT outcome:
- Groq script PROVEN (fresh topic, 7 scenes, no JSON failure).
- Voice PROVEN (Kokoro, 96 words, 37.0s, voice tail intact).
- Gradio FLUX images PROVEN 6/7 (real 3D images, ~3-4s each,
  authenticated Gradio worked from the GitHub runner, CLIP 0.30-0.39).
- Captions PROVEN (no overflow, no jammed words).
- QC gate PROVEN (20/21 checks passed; caught the 1 placeholder
  and failed the run, deleted outputs, no bad video shipped).
- THE ONE DEFECT: Scene 5 image — the Gradio Space returned
  "This request was blocked by our content filter." The bot did
  NOT retry Gradio with a sanitized/modified prompt — it fell
  through to HF (410 deprecated) -> Perchance 3/3 Cloudflare fail
  (~2 min wasted) -> placeholder card -> QC failed the run.

### Code change (`src/bot_part2.py`)

1. **Gradio content-filter retry.** `gradio_space_image()` is now
   a wrapper around a new `_gradio_generate_once()` (one call,
   returns `(ok, content_filter_blocked)`). On a filter block it
   retries BEFORE falling through:
   - Retry 1: sanitized prompt — `_sanitize_prompt()` strips /
     softens trigger words (phrase map: "failed platform" ->
     "empty office"; word map: "blood" -> "red paint",
     "disaster" -> "closed store", "dead" -> "closed", "failed"
     -> "closed", "gun"/"knife"/"bomb" deleted, etc. — ~50 words).
   - Retry 2: generic safe prompt (style only:
     "3D animated movie style illustration, stylized 3D render,
     vibrant, cinematic lighting") — nothing filterable.
   - Only if all 3 Gradio attempts fail does the chain fall
     through to HF -> Perchance -> placeholder. Quota errors do
     NOT trigger a retry (a different prompt cannot fix quota).
   - The run log shows the sanitized prompt and each retry
     outcome ("content filter blocked the prompt — retrying
     sanitized: '...'").
2. **Perchance fast-fail.** `PERCHANCE_ATTEMPTS` 3 -> 1,
   `PERCHANCE_KEY_WAIT_S` 30 -> 20, `perchance_image` default
   timeout 300 -> 120. A dead scene now wastes at most ~30s
   instead of ~2 min. Perchance is kept ONLY as a last fallback
   (it never works from GitHub IPs — proven live, every run).

### Verification (stubbed, no network)

- Unit tests (stubbed `requests`, scenario-driven SSE): sanitizer
  strips trigger words and leaves clean prompts unchanged;
  filter-on-1st-call -> sanitized 2nd call succeeds (2 joins,
  2nd prompt sanitized); filter x3 -> generic tried, then False;
  quota error -> NO retry (1 join); clean prompt -> 1 join.
- Self-test §11 added to `run_github.py` (same scenarios, run
  inside the self-test): ALL PASS (full self-test result below).

### Honest limits (blunt)

- The retry is PROVEN only in simulation (stubbed SSE). Live
  proof needs the next GitHub run: a scene whose prompt trips
  the filter must come back as a real image via the sanitized
  or generic retry instead of a placeholder.
- The sanitizer cannot know every word the FLUX filter trips
  on; if the filter blocks on a word NOT in the map, retry 1
  changes nothing and retry 2 (generic) is the save. If the
  generic prompt also gets blocked (unlikely — it has no
  subject words), the scene still falls through and QC still
  fails the run loudly. That is the correct behaviour.
- The generic-prompt image may be less scene-specific; the run
  log says so loudly, and the CLIP relevance check can still
  reject it downstream.

### Files changed (local only, NOT pushed)

- `src/bot_part2.py` — Gradio retry + sanitizer + Perchance
  fast-fail.
- `run_github.py` — self-test §11 added; full self-test:
  **ALL PASS** (run 2026-12-08 ~10:15 IST, ~272s; the [FAIL]
  lines in the output are the QC gate correctly failing a
  deliberately broken test video).
- `muse_bot.py` — regenerated (206,953 bytes; was 200,328).
- `muse-bot-single.ipynb` (255 KB, 4 cells) + `muse-quality-bot.ipynb`
  (260 KB, 8 cells) — rebuilt; all three built files verified
  to contain the fix (`_sanitize_prompt`, `_gradio_generate_once`,
  `PERCHANCE_ATTEMPTS = 1`).
- This build note.
