# Build note — AnimateDiff AI 2D animation (Dec 8, 2026)

Added FREE AI 2D animation to the Muse-Quality Bot. The bot now turns a
scene's still image into a short animated clip (real motion, not just
Ken Burns zoom) — automatically, no extra step for Sahil.

## What was added

- **AnimateDiff + IP-Adapter** (free, open-source, Apache 2.0 — no API
  key, no payment, no sign-up). SD 1.5 base (`runwayml/stable-diffusion-v1-5`)
  + motion adapter (`guoyww/animatediff-motion-adapter-v1-5-2`) + IP-Adapter
  (`h94/IP-Adapter`, `ip-adapter_sd15.bin`). The scene's image is passed
  as the IP-Adapter reference, so the character/scene stays the same and
  only subtle, natural motion is added (a head turn, a gesture, a drift —
  NOT chaotic morphing).
- **Where:** `src/bot_part3.py` — new `animate_scenes()` + `_load_anim_pipe()`
  + `_frames_to_mp4()`; `render_shot()` takes an optional `anim_clip`;
  `run_bot()` animates after images, before SFX/music. `muse_bot.py`
  regenerated from the parts (new `regen_muse_bot.py` keeps it in sync —
  verified byte-identical before editing).
- **SETUP (both builders):** separate `timeout 900 pip install -q
  diffusers transformers accelerate safetensors || true` step (same
  pattern as Kokoro — a failure never blocks core packages). torch
  already ships with Colab. Models (~5GB) download once at first use
  and are cached for the session.
- **Docs:** notebook intro + limits updated to describe the animation
  honestly (subtle 2s loops, NOT full acting/lip-sync).

## How it works (per run)

1. After images are fetched, the bot animates the **hook + first key
   scenes**: up to **3 scenes for Shorts** (scenes 0, 1, 2), **1 scene
   (hook) for long-form**.
2. Each clip: 16 frames at 8 fps = 2s, 25 steps, guidance 7.5,
   IP-Adapter scale 0.6, fixed seed (42 + scene), 512×896 vertical /
   896×512 landscape. The 2s clip is looped to fill the shot.
3. Detail shots (long-form second half) keep Ken Burns on the detail crop.

## Fallback (the important part)

Animation is a BONUS, never a dependency. The bot NEVER dies because
animation failed — every failure path falls back to Ken Burns stills:
- No CUDA GPU / torch missing / deps missing → log + Ken Burns.
- Pipeline load fails on GPU → retry once with CPU offload → else Ken Burns.
- Per-clip OOM → stop animating, rest use Ken Burns.
- Per-clip error → Ken Burns for that scene, try the next.
- Time budget: stop starting new clips after 10 min total; if one clip
  takes > 4 min, stop animating. The run always completes.

## Expected speed (published benchmarks, NOT measured live — no Colab
## run was possible from here)

- ~60–90s per 16-frame clip at 512×512 on a T4-class GPU (25 steps).
  At 512×896 vertical, expect ~90–150s per clip.
- 3 clips add ~3–8 min per Short. Plus one-time model download ~5GB
  (~2–4 min on Colab's network) on the first run only.
- A 30s Short should take ~10–15 min total in Colab (script + voice +
  images + animation + render). Long-form: +~2–3 min for the hook clip.

## What Sahil should expect

- The hook shot (and first 1–2 scenes) will have REAL motion — the
  character/scene gently moves instead of just zooming. The rest of the
  video still uses Ken Burns. Motion is subtle; this is NOT full 2D
  character acting, lip-sync, or the hand-made v3 quality.
- The run log says clearly per scene: "animated clip OK" or
  "animation failed (…) — Ken Burns for this scene."
- Same one-button flow: SETUP then RUN (or "Run all"). No manual steps.
- If Colab shows a "Review remote changes" dialog (notebook updated
  while his tab was open): tap **Cancel**, never "Save your changes",
  then reload.

## Verification done (no live Colab run possible)

- All files pass `py_compile` (parts, builders, muse_bot.py, regen script).
- Both notebooks rebuilt; SETUP + RUN/part3 cells contain AnimateDiff;
  RUN still sets `RESULT`; download cells intact.
- `muse-bot-single.ipynb` uploaded to Drive IN PLACE, same file ID
  `1DcUNNarJbIEpLwT_R5e-DG8kBX4O06Rm` — verified size 106,843 bytes
  on Drive = local. Same link as before.
- Simulation tests (local, no GPU): fallback returns `{}` cleanly;
  `_frames_to_mp4` makes a valid 2s MP4 from 16 frames; `render_shot`
  with a real dummy animated clip produces a valid 1080×1920 2.2s shot;
  Ken Burns path unchanged. All pass.
- Diff of `muse_bot.py` vs before: only the AnimateDiff addition
  (2 lines changed, 196 added).

## Files changed

- `src/bot_part3.py` (animation functions + render wiring)
- `muse_bot.py` (regenerated)
- `build_single.py`, `build_notebook.py` (SETUP + docs)
- `muse-bot-single.ipynb`, `muse-quality-bot.ipynb` (rebuilt)
- `regen_muse_bot.py` (new — keeps muse_bot.py in sync with src parts)
