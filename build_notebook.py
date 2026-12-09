#!/usr/bin/env python3
"""Assemble muse-quality-bot.ipynb from the src part files.

Cells:
  0  md    intro / how to use
  1  code  setup (installs, fonts, secrets)
  2  code  config (USER EDITS THIS: channel + topic + duration)
  3  code  part1: profiles + Groq script + Edge TTS voice
  4  code  part2: images (Perchance 3D only, no stock) + SFX + music
  5  code  selfcheck: self-check + self-fix loop (checks own output)
  6  code  part3: captions + assembly + thumbnail + upload pack + QC
  7  code  download cell
  8  md    limits + manual steps
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
OUT = os.path.join(HERE, "muse-quality-bot.ipynb")

INTRO_MD = """# 🎬 Muse-Quality Bot — YouTube Automation (Free)

**One notebook = script + voice + 3D-style images + video + captions + SFX + music + thumbnail + upload pack.**

### How to use (phone)
1. Upload this `.ipynb` to Google Colab (colab.research.google.com → Upload).
2. In Colab, left panel → 🔑 **Secrets** → add `GROQ_API_KEY` (toggle **Notebook access ON**). `PIXABAY_API_KEY` is no longer used — images are 3D illustrations only, no stock photos. Optional: add `HF_TOKEN` (free Hugging Face READ token) and images come from FLUX first — Perchance is the fallback without it.
3. Run cells **top to bottom**: Setup → Config → Part 1 → Part 2 → Part 3 → Download.
4. Edit only the **CONFIG** cell: channel + topic + duration. Everything else is automatic.
5. Watch the downloaded MP4. If it's good, upload it from YouTube Studio on your phone with the upload pack.

### Channels (never mixed — the bot knows each one's rules)
| Channel | Format | Visuals | Voice | Captions |
|---|---|---|---|---|
| `what-if-only` | Shorts 1080×1920, cuts every ~2.2s | stylized 3D comic-book (never photorealistic) | fast punchy Christopher | yellow Anton, white spoken word, upper |
| `loss-leader` | Shorts 1080×1920, cuts every ~2.2s (+ long-form) | 3D GTA style | deadpan Christopher | white/gold, upper |
| `the-forgotten-version` | Long-form 1920×1080, variable scene length (story-driven, never a fixed timer) | dark classical oil-painting style AI art (no real paintings) | calm natural Christopher | NO burned captions — 2–3 gold serif overlays only |
| `chat-stories` | Shorts 1080×1920, text-message chat on screen | fixed 3D avatars (Charger, Remote, Router, Fridge, Coffee, AirPods, Hair Dryer) + chat bubbles — NO scene images needed | per-character Kokoro voices (one voice per character) | NO burned captions — the chat text IS the visual |
| `relationship-stories` | Shorts 1080×1920, 45–60s, cuts every ~2.2s, 9–11 scenes | 3D Pixar-style illustrations, dramatic lighting, burgundy + gold palette, same character descriptions in every scene | Kokoro af_bella (warm dramatic female narration) | white Anton words + gold emphasis, burgundy-box callouts |

### What the bot does for every video
- Self-researching topics: every run the bot asks Groq for fresh topics (filtered against everything already used) — it never repeats a topic; the built-in 64-topic bank is only a fallback
- Groq script (hook first, open loop, head fake, debate + “Tomorrow…” tease, never says “subscribe”)
- Edge TTS voice: hook +2–3 dB louder with pitch up/down, 0.25 s music-bed lead-in, 80 ms fade-in, 0.3 s fade-out, ~0.15 s pauses between sentences
- One fresh 3D illustration per scene (Perchance only — no stock photos, no Pollinations, ever). If Perchance fails, a styled placeholder card is used and logged LOUDLY.
- AI 2D animation (AnimateDiff, free): the hook + first key scenes move for real (2s animated loops from the scene image); the rest use PIL energy motion. If animation fails, the whole video still builds — it never breaks the run.
- PIL energy motion (Shorts): impact shakes on emphasis words, whip-pan slide-ins, jump-cut scale jumps, hook zoom pulse — plus varied transitions (fade/slide/whip/impact), varied SFX on every cut, ducked background music
- Automated QC gate: decode/dimensions/duration, audio present + sane volume, voice lead-in, caption spacing + coverage, no frozen frames, CLIP image-relevance check (regenerates low scorers). A video that fails the gate is KEPT with its thumbnail, upload pack and a QC report (every failed check with its numbers) so you can watch it and decide — the run fails loudly but nothing is deleted.
- Word-by-word karaoke captions (Shorts), watermark only if you set one, thumbnail, upload pack, QC checks
"""

SETUP_CODE = """# ===== SETUP — run once per Colab session =====
import os, subprocess

def _sh(cmd):
    print("+", cmd, flush=True)
    r = subprocess.run(cmd, shell=True)
    print("  exit:", r.returncode, flush=True)
    return r

_sh("pip install -q \"edge-tts>=7.3.1,<8\" pillow requests numpy nest_asyncio gtts")
# NOTE: faster-whisper REMOVED from SETUP (it was large, slow, and kept
# failing in Colab with the av/metadata_errors bug). Caption timings use
# even word spacing, which is the same fallback the code already used.
# Kokoro is REQUIRED for the good voiceover (user: "I need that good
# voiceover"). Install separately so a Kokoro failure never blocks the
# core packages, but give it a generous 10-minute timeout — it is a
# large download and must not be skipped for speed. Kokoro's phonemizer
# needs the espeak system library, so install that first (this was the
# likely cause of the exit-1 failure). If it still fails, the bot falls
# back to gTTS (lower quality).
_sh("apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq espeak-ng >/dev/null 2>&1; true")
_r = _sh("timeout 600 pip install -q kokoro || true")
if _r.returncode != 0:
    print("  NOTE: kokoro install failed — voice will use gTTS fallback.", flush=True)
# AnimateDiff (FREE, open-source, Apache 2.0) — AI 2D animation: turns a
# scene's still image into a short animated clip (hook + first scenes).
# Install separately so a failure never blocks the core packages (same
# pattern as Kokoro). torch already ships with Colab, so this only adds
# diffusers + transformers + accelerate. If it fails, the bot falls back
# to Ken Burns stills and the run still works. Models (~5GB) download
# once at first use and are cached for the session.
_r = _sh("timeout 900 pip install -q diffusers transformers accelerate safetensors || true")
if _r.returncode != 0:
    print("  NOTE: animatediff deps failed — videos will use Ken Burns stills.", flush=True)
_sh("pip install -q playwright")
# Perchance needs a real browser to verify itself (Cloudflare check).
# If this fails, the bot uses styled placeholder cards for images and
# says so LOUDLY in the log — and the QC gate fails the run rather
# than shipping a video full of placeholders.
_sh("python -m playwright install chromium")  # Perchance uses chromium headless shell
# Anton font for captions (falls back to DejaVu Sans Bold if it fails)
_sh("mkdir -p ~/.fonts && curl -sL -o ~/.fonts/Anton-Regular.ttf "
    "https://github.com/google/fonts/raw/main/ofl/anton/Anton-Regular.ttf "
    "&& fc-cache -f >/dev/null 2>&1; ls ~/.fonts/ | head")

# Colab/Jupyter already runs an event loop, so asyncio.run() (used by
# Edge TTS + Perchance) fails without this patch. nest_asyncio lets the
# bot's asyncio.run() calls work inside the notebook's loop.
import nest_asyncio
nest_asyncio.apply()

from google.colab import userdata
for _k in ("GROQ_API_KEY", "PIXABAY_API_KEY", "HF_TOKEN"):
    try:
        _v = userdata.get(_k)
        if _v:
            os.environ[_k] = _v
    except Exception as e:
        print(_k, "not set:", e)
# HF images: the token alone turns them on (SETUP sets the flag so
# the user only has to add the secret — no extra env step).
if os.getenv("HF_TOKEN"):
    os.environ["HF_IMAGE_ENABLED"] = "1"
print("GROQ_API_KEY:", "set" if os.getenv("GROQ_API_KEY") else "MISSING - add in Secrets")
print("PIXABAY_API_KEY:", "set (unused — 3D-only, stock removed)" if os.getenv("PIXABAY_API_KEY") else "not set (fine — unused)")
print("HF_TOKEN:", "set — Hugging Face images ON (primary)" if os.getenv("HF_TOKEN") else "not set — Perchance only (add HF_TOKEN in Secrets for FLUX images)")
_sh("ffmpeg -version | head -n 1")
print("SETUP DONE.")
"""

CONFIG_CODE = """# ===== CONFIG — EDIT THESE LINES, then run the cells below in order =====
CHANNEL = "what-if-only"   # what-if-only | loss-leader | the-forgotten-version | chat-stories | relationship-stories
TOPIC = ""                 # "" = bot researches a fresh topic itself (never repeats) | or type your own
DURATION_S = 30            # Shorts: 30-45 | Forgotten Version long-form: 480-780 | long-form (LL/Chat/Relationship): 600 (10-min cap, DURATION_S >= 180 auto-selects long-form mode)
WATERMARK_TEXT = ""        # "" = blended own channel name (default, small + low-opacity, bottom-right) | "none" = no watermark | custom text

import os
os.environ["WATERMARK"] = WATERMARK_TEXT
print("Config:", CHANNEL, "|", TOPIC or "(auto-research)", "|", DURATION_S, "s",
      "| watermark:", repr(WATERMARK_TEXT))
"""

DOWNLOAD_CODE = """# ===== DOWNLOAD =====
from google.colab import files
import os
for _k in ("video", "thumb", "pack"):
    _p = RESULT.get(_k)
    if _p and os.path.exists(_p):
        print("Downloading:", _p)
        files.download(_p)
print("Done. Watch the MP4, then upload from YouTube Studio on your phone "
      "using the upload pack.")
"""

LIMITS_MD = """## ⚠️ Honest limits (read this)

- **Perchance automation is fragile.** Perchance has no public API — the bot drives a headless browser to verify itself (Cloudflare Turnstile) with a modern user-agent, challenge wait, and 3 retries. If Turnstile still blocks it, the bot uses styled placeholder cards (with the scene text) and says so LOUDLY in the log — and the QC gate fails the run rather than shipping a video full of placeholders. If images keep failing, enable the optional Hugging Face path (see BUILD-NOTE-3D-ONLY.md) or generate images in the Perchance website in your browser.
- **Not full character animation.** AnimateDiff adds real but subtle motion (2-second loops: a head turn, a gesture, a camera drift) to the hook + first key scenes; the rest of the video uses Ken Burns zoom/pan. It is NOT full acting or lip-sync — that needs Blender or paid AI video.
- **Character consistency drifts.** Free AI images won't keep the exact same face/design in every shot. The bot reuses the same image with different crops inside one scene to keep continuity, and a fresh image per scene.
- **Voice is Edge TTS, not the locked channel voices.** It is the best free voice found (“thik hi h”). The locked voices (MAI_03 / Chip / vdc_5723) only exist in Muse's own studio.
- **Long-form takes a while.** A 10-minute episode renders shot-by-shot in Colab — expect tens of minutes. Keep the Colab tab open and the phone charging.
- **Fact-check Loss Leader numbers yourself** before uploading — the script prompt forbids invented numbers, but an LLM can still be wrong. Never publish a number you haven't verified.
- **You upload.** The bot never logs into YouTube and never auto-publishes. You review every video and upload it yourself.
"""

def _cell(cell_type, source, md=False):
    lines = source.splitlines(keepends=True)
    # nbformat wants each line as a separate string; keep trailing newline
    src = [ln if ln.endswith("\n") else ln + "\n" for ln in lines]
    if cell_type == "markdown":
        return {"cell_type": "markdown", "metadata": {},
                "source": src}
    return {"cell_type": "code", "execution_count": None, "metadata": {},
            "outputs": [], "source": src}

def read_part(name):
    with open(os.path.join(SRC, name)) as f:
        return f.read()

def main():
    cells = [
        _cell("markdown", INTRO_MD, md=True),
        _cell("code", SETUP_CODE),
        _cell("code", CONFIG_CODE),
        _cell("code", read_part("bot_part1.py")),
        _cell("code", read_part("bot_part2.py")),
        _cell("code", read_part("bot_selfcheck.py")),
        _cell("code", read_part("bot_part3.py")),
        _cell("code", DOWNLOAD_CODE),
        _cell("markdown", LIMITS_MD, md=True),
    ]
    nb = {
        "nbformat": 4,
        "nbformat_minor": 0,
        "metadata": {
            "kernelspec": {"display_name": "Python 3",
                           "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.11"},
        },
        "cells": cells,
    }
    with open(OUT, "w") as f:
        json.dump(nb, f, indent=1)
    print(f"Wrote {OUT} ({os.path.getsize(OUT)//1024} KB, "
          f"{len(cells)} cells)")

if __name__ == "__main__":
    main()
