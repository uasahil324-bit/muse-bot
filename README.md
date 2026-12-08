# 🎬 Muse-Quality Bot — YouTube Automation (Free)

A single Google Colab notebook that makes videos as close as possible to
Muse's hand-made quality — for free, from a phone.

**File:** [`muse-quality-bot.ipynb`](sandbox://workspace/your_files/muse-quality-bot/muse-quality-bot.ipynb)

## What it makes

| Channel | Format | Visuals | Voice | Captions |
|---|---|---|---|---|
| What IF Only | Shorts 1080×1920, cut every ~2.2 s | stylized 3D comic-book (never photorealistic) | fast punchy Edge Christopher | yellow Anton, white spoken word, upper |
| Loss Leader | Shorts 1080×1920, cut every ~2.2 s (+ long-form) | 3D GTA style | deadpan Edge Christopher | white/gold, upper |
| The Forgotten Version | Long-form 1920×1080, **variable scene length — story-driven, no fixed timer** | dark classical museum art / public-domain art | calm natural Edge Christopher | NO burned captions — 2–3 gold serif overlays only |

Every video gets: Groq script (hook first, open loop, head fake, debate +
“Tomorrow…” tease, never says “subscribe”), Edge TTS voice (hook +2–3 dB
louder with pitch up/down, 0.25 s lead-in, 80 ms fade-in, 0.3 s fade-out,
~0.15 s pauses), one fresh image per scene, Ken Burns motion, varied
transitions, varied SFX on every cut, ducked background music, thumbnail,
upload pack, and QC checks.

## How to run it (phone, Colab)

1. Download `muse-quality-bot.ipynb` to the phone.
2. Open [Google Colab](https://colab.research.google.com) → **Upload** → pick the file.
3. Left panel → 🔑 **Secrets** → add `GROQ_API_KEY` and `PIXABAY_API_KEY`
   (turn **Notebook access ON** for each).
4. Run cells top to bottom: **Setup → Config → Part 1 → Part 2 → Part 3 → Download**.
5. Edit only the **CONFIG** cell before running Part 1:
   - `CHANNEL = "what-if-only"` (or `"loss-leader"` / `"the-forgotten-version"`)
   - `TOPIC = "Thanos at a self-checkout"`
   - `DURATION_S = 30` (Shorts: 30–45; Forgotten Version long-form: 480–780)
   - `WATERMARK_TEXT = ""` (no watermark) or `"@WHATIFONLY"` / `"@LOSSLEADER"`
6. Watch the downloaded MP4. If it's good, upload it from YouTube Studio
   on the phone using the upload-pack TXT file.

## Daily loop (target: 9 Shorts + 1 long-form)

Run the notebook once per video — change only TOPIC (and CHANNEL) in the
CONFIG cell and run Part 1 → Part 2 → Part 3 again. No re-install needed
in the same Colab session. If Colab restarts, re-run Setup once.

Suggested order: 3× What IF Only → 3× Loss Leader → 3× Forgotten Version
Shorts (if any) → 1× Forgotten Version long-form.

## Image sources (in order, per scene)

1. **Perchance** — free, unlimited, no watermark, 3D-style AI images.
   Needs a headless browser check; can be blocked (see limits).
2. **Wikimedia Commons** — Forgotten Version only, public-domain art first.
3. **Pixabay** — stock photos (needs the API key).
4. **Pollinations** — last resort only (user rejected it for watermark/quality).
5. Procedural gradient placeholder — only so a run never dies.

## Files in this folder

- `muse-quality-bot.ipynb` — the notebook (the deliverable).
- `README.md` — this file.
- `BUILD-NOTE.md` — what could NOT be implemented and why + manual steps.
- `build_notebook.py` + `src/bot_part1.py`, `src/bot_part2.py`,
  `src/bot_part3.py` — the notebook's source, so it can be rebuilt/edited.
  Rebuild with: `python3 build_notebook.py`
