# Muse Bot — Single File, ONE Button

One file, one tap. No config, no scrolling, no separate files — the whole bot lives inside the notebook. Just open it and tap **"Run all"**.

## Run it in 3 steps (phone)

1. **Open the link** — [muse-bot-single.ipynb](https://drive.google.com/file/d/1DcUNNarJbIEpLwT_R5e-DG8kBX4O06Rm/view) (Google Drive → "Open with" → Colab).
2. **Tap "Run all"** (top toolbar) — ONE button. Everything runs by itself, in order: setup → script → voice → 3D images → video → captions → SFX → music → thumbnail → upload pack → **video downloads to your phone automatically**. First run takes a few minutes (it installs the tools once).
3. **Wait, then watch the video** — the MP4 (plus thumbnail + upload pack) lands in your phone's Downloads folder by itself. If it is good, upload it from YouTube Studio on your phone using the upload pack (title, description, hashtags, best time).

## You do not need to configure anything

- **Topic:** the bot picks one itself from a curated list (64 topics) for your channel — and never repeats a topic in the same session. It prints `TOPIC (auto): ...` so you can see what it chose.
- **Want your own topic?** Optional: type it in the CONFIG cell (`TOPIC = "your topic"`). If CONFIG is empty, the bot auto-picks.
- **Want another channel?** Optional: change `CHANNEL` in CONFIG to `loss-leader` or `the-forgotten-version`. Default is `what-if-only`.

## If a run fails

- Just tap **"Run all" again** — the bot retries the voice (Edge TTS → gTTS backup) and images (Perchance → Pixabay → Pollinations) by itself.
- Check the SETUP output once: both `GROQ_API_KEY` and `PIXABAY_API_KEY` must say `set` (they are in Colab Secrets already).

## What is inside (nothing cut)

Groq script with all channel rules, Edge TTS voice (hook +2–3 dB, pitch up/down, 0.25 s lead-in, 80 ms fade-in, 0.3 s fade-out, 0.15 s pauses) + gTTS fallback + per-scene retry, Perchance 3D images with all fallbacks, Ken Burns motion + varied transitions, word-by-word captions, SFX, ducked background music, watermark, thumbnail, upload pack, QC — all three channel profiles (What IF Only, Loss Leader, Forgotten Version) with their locked rules. The code lives in the single RUN cell you never need to open.
