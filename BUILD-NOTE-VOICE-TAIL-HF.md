# Build note — Voice-tail fix + Hugging Face images (primary)

Date: 2026-12-08 (local files only — NOT pushed to GitHub; parent handles push + Drive).

## 1. Voice-tail truncation bug — FIXED

Root cause: `concat_xfade` eats one transition overlap per cut
(fade 0.40s, slide 0.40s, whip 0.18s, impact 0.08s, push/pull 0.30s),
then `run_bot` set `total_dur` from the shortened video and cut the
audio to it. The lost ~4s was the end of the debate + "Tomorrow..."
tease. The QC gate did not catch it (duration check was
self-referential).

Fix (src/bot_part3.py, main Shorts path):
- Each shot is rendered LONGER by its outgoing transition's
  duration (`render_shot_pil(..., extra_s=out_tdur)` /
  `render_shot(..., render_dur)`; `render_durs` carries the rendered
  file durations). The xfade consumes the extra; the visible timeline
  stays aligned with the voice. The final shot gets no tail (no
  outgoing transition).
- `run_bot` now passes `expected = PROC_DUR` to `qc_video` — the
  processed voice duration (voice_proc.wav already contains the
  0.25s lead-in, so PROC_DUR *is* voice + lead-in). The duration
  check now verifies video ≈ voice instead of video ≈ itself.
- Videos become ~3–4s longer; endings are kept. Intended, approved.
- The AnimateDiff path also uses `render_dur` (its clip already
  carried the tail); the zoompan fallback uses `render_dur`.
- Chat Stories path deliberately NOT changed: its video is built
  from voice timings with a hard-cut stills concat (no xfade, so no
  truncation) and is intentionally `PROC_DUR + 2.5s` (debate-card
  hold, `CHAT_DEBATE_S = 2.5`) — passing PROC_DUR there would fail
  good videos. Its QC still uses its own `total_dur`.

## 2. Hugging Face images — PRIMARY, Perchance fallback

Image chain is now: **HF (FLUX.1-schnell) → Perchance → placeholder**.
(src/bot_part2.py `fetch_scene_image` reordered; `hf_image()` is the
real implementation — FLUX.1-schnell first, SDXL fallback on a bad
response. A response is only accepted when it validates as an image
and passes the existing dedup + CLIP checks; up to 2 regenerations
as before. Each image's source is logged as hf / perchance /
placeholder in the run summary.)

- Enabled only when `HF_TOKEN` is set AND `HF_IMAGE_ENABLED=1`.
  No token → behaviour is exactly as before (Perchance first).
  No new required secret; nothing breaks without the token.
- Aspect: vertical 512x896 for Shorts, landscape 896x512 for
  long-form. Same 3D-style prompt as Perchance (style lock kept).
- GitHub workflow (`.github/workflows/bot.yml`): passes
  `HF_TOKEN: ${{ secrets.HF_TOKEN }}` (empty string when the secret
  does not exist — no failure) and `HF_IMAGE_ENABLED: "1"`. Adding
  the `HF_TOKEN` secret alone turns HF on.
- Colab builders (`build_single.py`, `build_notebook.py`): read
  `HF_TOKEN` from Colab Secrets like `GROQ_API_KEY`; when present
  they set `HF_IMAGE_ENABLED=1` automatically. Missing → HF off,
  logged.
- No token value is hardcoded anywhere (only secret references).
  Perchance client untouched as fallback. No stock/Pollinations
  (already removed). No auto-upload.

## 3. Verification (local, 2026-12-08)

- `py_compile` passes on all changed files.
- `python3 run_github.py --self-test` → **ALL PASS** (run twice).
- Voice-tail simulation (7 shots × 1.0s, all fade, 0.40s overlap):
  shot sum 7.00s, xfade overlap 2.40s, fixed video **7.00s** (old
  code: 4.60s), voice 7.00s → **0.00s truncated**.
  Frame at 3.5s matches shot 3 (diff 4.6 vs next-best 20.8) — shot
  content aligned to voice. QC **PASSES** the fixed video and
  **FAILS** the truncated (old-style) video with reason
  "duration within +/-2s" (4.60s vs 7.0s).
- HF simulation (stubbed HTTP, fake JPEG): HF-off → `hf_image`
  returns False, zero HTTP calls. HF-on → FLUX called with
  512x896 + `Bearer` token; `fetch_scene_image` uses HF first,
  landscape 896x512.
- Regenerated `muse_bot.py` (181,753 bytes) and both notebooks
  (`muse-bot-single.ipynb` 231,012 bytes, 4 cells;
  `muse-quality-bot.ipynb` 235,572 bytes, 8 cells). Both contain
  `def hf_image`, `HF_ENABLED`, `extra_s`, `HF_TOKEN` in SETUP.

## 4. Still unverified live (needs a real token + live runs)

- HF needs a real free token (huggingface.co → Settings → Access
  Tokens → READ) added as GitHub Secret `HF_TOKEN` (and Colab
  Secret for Colab runs). No live HF image has been generated yet.
- Perchance from GitHub runner IPs is still unproven (it failed
  7/7 scenes in the first live run); HF is the fix for that, but
  only a live run proves it.
- The voice-tail fix is proven in simulation only — the first live
  Loss Leader run must be listened to end-to-end (debate + tease
  audible) before calling it proven.
- Drive notebooks NOT updated (parent handles that). Nothing
  pushed to GitHub.

## Files changed

- `src/bot_part3.py` (tail fix + QC expected)
- `src/bot_part2.py` (HF primary, chain reorder)
- `run_github.py` (self-test sections 7 + 8)
- `.github/workflows/bot.yml` (HF_TOKEN passthrough)
- `build_single.py`, `build_notebook.py` (HF_TOKEN from Colab Secrets)
- `muse_bot.py`, `muse-bot-single.ipynb`, `muse-quality-bot.ipynb`
  (regenerated)
- `BUILD-NOTE-VOICE-TAIL-HF.md` (this note)
