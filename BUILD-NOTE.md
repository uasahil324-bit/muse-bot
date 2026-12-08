# Build note — Muse-Quality Bot

Built 2026-12-08. All 6 notebook code cells pass `py_compile`. Pure
functions (captions, shot planning, SFX, music, thumbnail, upload pack)
and a mini FFmpeg pipeline (zoompan shot + xfade + sidechain-compressed
audio mix + burned subtitles → 1080×1920 H.264/AAC MP4) were smoke-tested
locally and pass. The full pipeline was NOT run end-to-end (no Groq key,
no Perchance access, no Colab here) — first Colab run is the real test.

## What could NOT be implemented (honest limits)

1. **Perchance automation is fragile — the biggest risk.**
   Perchance has no public API. The bot uses the unofficial `perchance`
   PyPI package, which fetches a browser-verified userKey with headless
   Playwright/Firefox and then calls the generate endpoint. Cloudflare
   Turnstile can block headless browsers at any time, and Perchance can
   change its endpoints. Mitigation built in: per-scene fallback chain
   (Perchance → Wikimedia/Pixabay → Pollinations → placeholder) and a
   clear log line saying which source each image came from. If Perchance
   keeps failing, generate images on the Perchance website in the phone
   browser and use them as the video's images manually.
2. **No true 3D animation.** The bot animates 3D-*style* stills
   (Ken Burns zoom/pan, whip pans, impact cuts, pull-out reveals).
   Real character animation needs Blender or paid AI video (Veo/Kling),
   which is not free/unlimited. Google Flow's 5 free Veo clips/day is
   the closest free option and is NOT wired into the bot.
3. **Character consistency drifts.** Free AI images do not keep the exact
   same face/design across shots. The bot reuses one image with different
   crops inside a scene to protect continuity, and uses a fresh image per
   scene — but Doom/Thanos will still look slightly different shot to shot.
4. **Voice is Edge TTS, not the locked channel voices.** MAI_03 / Chip /
   vdc_5723 only exist in Muse's own studio. Edge `en-US-ChristopherNeural`
   is the best free voice found (user: “thik hi h”). SSML pitch/rate/breaks
   approximate the locked delivery (hook louder + pitch up/down, 0.15 s
   pauses, 0.25 s lead-in, 80 ms fade-in, 0.3 s fade-out).
5. **Anton font is downloaded at setup; if the download fails the bot
   falls back to DejaVu Sans Bold** for captions/watermark/thumbnail.
6. **Loss Leader facts are NOT independently verified by the bot.**
   The script prompt forbids invented numbers and prefers qualitative
   phrasing when unsure — but an LLM can still be wrong. The user must
   verify every number before uploading.
7. **No auto-upload, no YouTube login.** By the user's standing rule.
   The bot writes an upload pack; the user uploads from the phone.
8. **Forgotten Version visuals are AI paintings or Wikimedia art,**
   not a curated museum-art pack. AI images are used as reconstructions;
   the upload pack says so. For the true public-domain-art look, the
   user can still use Muse's hand-made image packs.
9. **Render time.** A 10-minute long-form renders shot-by-shot; expect
   tens of minutes in Colab. Keep the tab open and the phone charging.

## What the user must do manually

- Add `GROQ_API_KEY` + `PIXABAY_API_KEY` to Colab Secrets (notebook access ON).
- Edit the CONFIG cell per video (channel + topic + duration).
- Watch every MP4 before uploading; upload from YouTube Studio by hand.
- Rotate the Groq key (it was exposed in chat on 2026-12-08).
- Verify Loss Leader numbers; check the thumbnail's 16:9 crop in Studio.

## Bugs found and fixed during build

- `sidechaincompress` has no `level` option (and `alimiter` has no plain
  `level` option) in stock FFmpeg — removed those flags; music ducking
  now uses `threshold/ratio/attack/release` only. Verified by the smoke test.
- `build_ass` now falls back to plain per-scene line events if Edge TTS
  returns no word timings for a scene, so captions never silently vanish.
