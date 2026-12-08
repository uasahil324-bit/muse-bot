#!/usr/bin/env python3
"""Build muse-bot-single.ipynb — ONE file, ONE button (Run all).

Cells: 0 markdown, 1 CONFIG (TOPIC="" = auto-pick), 2 SETUP, 3 RUN
(full bot + auto-download). The RUN cell holds the entire pipeline
(muse_bot.py, verified 42 functions, all features intact).
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "muse-bot-single.ipynb")

INTRO_MD = """# 🎬 Muse Bot — One Button. One Tap. Done.

**Just tap "Run all."** No config needed — the bot picks a topic itself, makes the whole video, and downloads it to your phone. (Optional: type your own topic in CONFIG.)

New: AI 2D animation (AnimateDiff, free) — the hook + first scenes move for real. If animation fails, the video still builds with Ken Burns motion.

New: self-researching topics — every run the bot asks Groq for fresh topics (filtered against everything already used), so topics never repeat. The built-in 64-topic bank is only a fallback.

New: Chat Stories channel — text-message conversations (Charger, Remote, Router, Fridge, Coffee, AirPods, Hair Dryer) with fixed avatars + per-character voices. Set CHANNEL = "chat-stories" in CONFIG to try it.

New: It Happened To Me — relationship drama Shorts (betrayal, weddings, family drama, revenge), first-person narration, banger hook with numbers, high stakes, one big twist, debate + "Tomorrow..." tease. Set CHANNEL = "relationship-stories" in CONFIG to try it.

New: 3D illustrations only (no stock photos, no Pollinations) + automated QC gate — a bad video fails the run instead of shipping.
"""

CONFIG_CODE = """# ===== CONFIG — you can leave this alone. Just tap "Run all". =====
CHANNEL = "what-if-only"   # what-if-only | loss-leader | the-forgotten-version | chat-stories | relationship-stories
TOPIC = ""                 # "" = bot picks a topic itself | or type your own
DURATION_S = 30            # Shorts: 30-45 | Forgotten Version long-form: 480-780 | long-form (LL/Chat/Relationship): 600 (10-min cap, DURATION_S >= 180 auto-selects long-form mode)
WATERMARK_TEXT = ""        # "" = blended own channel name (default, small + low-opacity, bottom-right) | "none" = no watermark | custom text

import os
os.environ["WATERMARK"] = WATERMARK_TEXT
print("Config:", CHANNEL, "|", TOPIC or "(auto-pick)", "|", DURATION_S, "s",
      "| watermark:", repr(WATERMARK_TEXT))
"""

SETUP_CODE = """# ===== SETUP — run once per session ("Run all" does it) =====
import os, subprocess
def _sh(cmd):
    print("+", cmd, flush=True)
    r = subprocess.run(cmd, shell=True)
    print("  exit:", r.returncode, flush=True)
    return r
_sh("pip install -q \"edge-tts>=7.3.1,<8\" pillow requests numpy nest_asyncio gtts playwright")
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
_sh("python -m playwright install chromium")  # Perchance uses chromium headless shell
_sh("mkdir -p ~/.fonts && curl -sL -o ~/.fonts/Anton-Regular.ttf "
    "https://github.com/google/fonts/raw/main/ofl/anton/Anton-Regular.ttf "
    "&& fc-cache -f >/dev/null 2>&1; true")
import nest_asyncio; nest_asyncio.apply()
from google.colab import userdata
for _k in ("GROQ_API_KEY", "PIXABAY_API_KEY", "HF_TOKEN"):
    try:
        _v = userdata.get(_k)
        if _v: os.environ[_k] = _v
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

PREAMBLE = '''# ===== RUN — the whole bot lives in this one cell =====
# (You never need to open it. Just tap "Run all".)
# ===== AUTO-TOPIC: TOPIC empty in CONFIG = the bot researches a fresh
# topic itself (Groq, filtered against used topics) and falls back to
# its built-in bank if research fails. The pick happens inside the bot
# code below (pick_topic_auto in Part 1), so this preamble only passes
# TOPIC through — it does NOT pick from a fixed list any more.
import os
# Standalone-safe: if CONFIG was not run first, fall back to defaults so
# this cell works even when tapped directly (true one-button operation).
CHANNEL = globals().get("CHANNEL", "what-if-only")
TOPIC = globals().get("TOPIC", "")
DURATION_S = globals().get("DURATION_S", 30)
WATERMARK_TEXT = globals().get("WATERMARK_TEXT", "")
os.environ["WATERMARK"] = WATERMARK_TEXT
if not TOPIC.strip():
    print("TOPIC: (auto — bot will research a fresh topic)")
else:
    print(f"TOPIC (yours): {TOPIC}")

'''

DOWNLOAD_CODE = """
# ===== AUTO-DOWNLOAD: video + thumbnail + upload pack to your phone =====
from google.colab import files
for _k in ("video", "thumb", "pack"):
    _p = RESULT.get(_k)
    if _p and os.path.exists(_p):
        print("Downloading:", _p)
        files.download(_p)
print("Done. Watch the MP4, then upload from YouTube Studio on your phone "
      "using the upload pack.")
"""

bot = open(os.path.join(HERE, "muse_bot.py")).read()
RUN_CODE = PREAMBLE + bot + DOWNLOAD_CODE

def _cell(cell_type, source):
    lines = source.splitlines(keepends=True)
    src = [ln if ln.endswith("\n") else ln + "\n" for ln in lines]
    if cell_type == "markdown":
        return {"cell_type": "markdown", "metadata": {}, "source": src}
    return {"cell_type": "code", "execution_count": None, "metadata": {},
            "outputs": [], "source": src}

cells = [
    _cell("markdown", INTRO_MD),
    _cell("code", CONFIG_CODE),
    _cell("code", SETUP_CODE),
    _cell("code", RUN_CODE),
]
nb = {
    "nbformat": 4, "nbformat_minor": 0,
    "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python",
                       "name": "python3"},
        "language_info": {"name": "python", "version": "3.11"},
    },
    "cells": cells,
}
with open(OUT, "w") as f:
    json.dump(nb, f, indent=1)
print(f"Wrote {OUT} ({os.path.getsize(OUT)//1024} KB, {len(cells)} cells)")
for i, c in enumerate(cells):
    print(f"  cell {i} ({c['cell_type']}): {len(c['source'])} lines")
