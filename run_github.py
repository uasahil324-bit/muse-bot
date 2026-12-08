#!/usr/bin/env python3
"""Muse-Quality Bot — GitHub Actions runner.

Runs the SAME bot as the Colab notebook (muse_bot.py), but on a free
GitHub Actions CPU runner instead of Colab. Sahil does nothing — the
workflow runs on a schedule and the finished video lands in the
Actions tab as a downloadable artifact.

HOW IT WORKS
------------
muse_bot.py is written for Colab (paths under /content, keys from
Colab Secrets, download via google.colab). This runner does NOT edit
that file. Instead it:
  1. reads config from environment variables (CHANNEL / TOPIC /
     DURATION_S / WATERMARK, with the same defaults as the Colab CONFIG),
  2. when TOPIC is empty, the bot researches a fresh topic itself
     via Groq (filtered against used_topics.json so topics never
     repeat — the file is persisted between runs by the workflow's
     actions/cache step) and falls back to its built-in bank if
     research fails. A TOPIC given in the workflow input is used
     as-is (and recorded in used_topics.json too),
  3. loads muse_bot.py, patches ONLY the two Colab paths
     ("/content/mqbot" -> ./mqbot, "/content/output" -> ./output),
     and execs it in a namespace where CHANNEL / TOPIC / DURATION_S
     are already defined (exactly how the notebook RUN cell does it).

ANIMATEDIFF ON GITHUB: NO. GitHub free runners are CPU-only (no GPU),
and AnimateDiff needs a CUDA GPU. The bot's own code already gates
animation behind a CUDA check, so on GitHub it logs
"no CUDA GPU found — using Ken Burns stills" and builds the video
with Ken Burns motion, exactly like the Colab bot did before
AnimateDiff was added. AnimateDiff stays Colab-only.

KEYS: GROQ_API_KEY + PIXABAY_API_KEY come from GitHub Secrets
(workflow env). They are NEVER written to any file. If GROQ_API_KEY
is missing the run fails fast with a clear message instead of
dying halfway through script generation.

Usage:
    GROQ_API_KEY=... PIXABAY_API_KEY=... python3 run_github.py
    python3 run_github.py --self-test   # no keys/network needed
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOT_FILE = os.path.join(HERE, "muse_bot.py")
TOPICS_FILE = os.path.join(HERE, "topics.json")
USED_FILE = os.path.join(HERE, "used_topics.json")

# Colab-only strings in muse_bot.py, replaced at runtime (the file on
# disk is never modified, so the Colab notebook keeps working as-is).
PATCHES = [
    ('OUT = "/content/mqbot"', 'OUT = "mqbot"'),
    ('final_dir = "/content/output"', 'final_dir = "output"'),
]
# NOTE: no patch for the bot's own "add it in Colab Secrets" error
# message — the runner fails fast with a clear message when
# GROQ_API_KEY is missing, before the bot ever runs, so that
# message can never trigger from here.


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def load_topics():
    with open(TOPICS_FILE) as f:
        return json.load(f)


def load_patched_bot():
    """Read muse_bot.py, apply the Colab-path patches, return source."""
    src = open(BOT_FILE).read()
    for old, new in PATCHES:
        if old not in src:
            raise RuntimeError(
                f"Patch anchor not found in muse_bot.py: {old!r}. "
                "The bot file changed — update PATCHES in run_github.py.")
        src = src.replace(old, new)
    return src


def run_bot():
    channel = os.environ.get("CHANNEL", "what-if-only").strip() or "what-if-only"
    topic = os.environ.get("TOPIC", "").strip()
    try:
        duration_s = int(os.environ.get("DURATION_S", "30"))
    except ValueError:
        duration_s = 30
    watermark = os.environ.get("WATERMARK", "")

    if not os.environ.get("GROQ_API_KEY"):
        print("ERROR: GROQ_API_KEY is missing.", flush=True)
        print("Add it as a GitHub Secret: repo -> Settings -> Secrets and "
              "variables -> Actions -> New repository secret -> "
              "name GROQ_API_KEY, value = your Groq key.", flush=True)
        print("The bot cannot write a script without it, so the run stops "
              "here instead of failing halfway.", flush=True)
        return 2
    if not os.environ.get("PIXABAY_API_KEY"):
        print("NOTE: PIXABAY_API_KEY is missing — stock-photo fallback is "
              "off (Perchance/Pollinations still work).", flush=True)

    if not topic:
        # Empty = let the bot research a fresh topic itself (Groq,
        # filtered against used_topics.json, bank fallback inside
        # the bot). The bot prints the picked topic in the log.
        log("TOPIC: (auto — the bot will research a fresh topic)")
    else:
        log(f"TOPIC (yours): {topic}")

    os.environ["WATERMARK"] = watermark
    log(f"Config: channel={channel} | duration={duration_s}s | "
        f"watermark={watermark!r}")
    log("GitHub runner: CPU-only, no GPU — AnimateDiff off, "
        "Ken Burns stills motion (same as the pre-animation Colab bot).")

    src = load_patched_bot()
    namespace = {
        "__name__": "__main__",
        "__file__": BOT_FILE,
        "CHANNEL": channel,
        "TOPIC": topic,
        "DURATION_S": duration_s,
    }
    t0 = time.time()
    try:
        exec(compile(src, BOT_FILE, "exec"), namespace)
    except SystemExit as e:
        raise
    except Exception as e:
        print(f"\nBOT FAILED: {type(e).__name__}: {e}", flush=True)
        print("Check the log above for the failing step. Fallbacks "
              "(script template, voice engines, image sources) already "
              "ran inside the bot — this error means all of them failed "
              "or rendering crashed.", flush=True)
        return 1
    took = time.time() - t0

    result = namespace.get("RESULT") or {}
    topic = namespace.get("TOPIC", topic) or topic
    video = result.get("video", "")
    thumb = result.get("thumb", "")
    pack = result.get("pack", "")
    ok = bool(video and os.path.exists(video))
    print("\n================ GITHUB RUN SUMMARY ================")
    print(f"Channel:  {channel}")
    print(f"Topic:    {topic}")
    print(f"Video:    {video}")
    print(f"Thumb:    {thumb}")
    print(f"Pack:     {pack}")
    print(f"QC:       {'PASS' if result.get('qc_ok') else 'REVIEW NEEDED'}")
    print(f"Time:     {took / 60:.1f} min")
    print("Download the files from the Actions tab -> this run -> "
          "Artifacts.")
    print("====================================================")
    return 0 if ok else 1


def self_test():
    """No keys, no network. Checks the runner's own wiring:
    patches apply, patched source compiles, topic bank matches
    the bot's built-in bank, research functions exist,
    AnimateDiff gate returns False without a GPU."""
    fails = []

    import re

    def check(name, cond, detail=""):
        print(f"  [{'PASS' if cond else 'FAIL'}] {name} {detail}")
        if not cond:
            fails.append(name)

    print("--- run_github.py self-test ---")
    # 1. patches apply + patched source compiles
    try:
        src = load_patched_bot()
        check("patches apply", True)
        check("no /content/mqbot left",
              '"/content/mqbot"' not in src)
        check("no /content/output left",
              '"/content/output"' not in src)
        compile(src, BOT_FILE, "exec")
        check("patched bot compiles", True)
    except Exception as e:
        check(f"patch/compile ({e})", False)
        src = ""
    # 2. topic bank loads + the bot's built-in bank matches it +
    #    the bot defines the research functions (topic picking now
    #    lives inside the bot, not in this runner).
    # (save/restore used_topics.json — a test must not mark real
    # topics as used)
    used_backup = None
    try:
        used_backup = open(USED_FILE).read()
    except Exception:
        pass
    try:
        bank = load_topics()
        check("topic bank loads",
              set(bank) == {"what-if-only", "loss-leader",
                            "the-forgotten-version"},
              f"({sum(len(v) for v in bank.values())} topics)")
        m2 = re.search(r"TOPIC_BANK = \{.*?\n\}\n", src, re.S)
        ns2 = {}
        exec(m2.group(0), ns2)
        check("bot's built-in bank matches topics.json",
              ns2.get("TOPIC_BANK") == bank)
        check("research_topic + pick_topic_auto defined in bot",
              "def research_topic(" in src
              and "def pick_topic_auto(" in src
              and "def _topic_is_duplicate(" in src)
    except Exception as e:
        check(f"topic bank ({e})", False)
    finally:
        try:
            if used_backup is None:
                os.remove(USED_FILE)
            else:
                open(USED_FILE, "w").write(used_backup)
        except Exception:
            pass
    # 3. AnimateDiff gate: no CUDA here -> must be False, so the bot
    #    would use Ken Burns stills on a GitHub CPU runner.
    try:
        import re
        m = re.search(r"def _anim_available\(\):.*?return False\n",
                      src, re.S)
        ns = {}
        exec(m.group(0), ns)
        check("AnimateDiff gate = False without GPU",
              ns["_anim_available"]() is False)
    except Exception as e:
        check(f"anim gate ({e})", False)
    # 4. missing-key guard: run_bot() with no GROQ_API_KEY must exit 2
    try:
        import subprocess
        env = dict(os.environ)
        env.pop("GROQ_API_KEY", None)
        r = subprocess.run([sys.executable, __file__],
                           capture_output=True, text=True, env=env,
                           timeout=60)
        check("missing GROQ_API_KEY fails fast (exit 2)",
              r.returncode == 2 and "GROQ_API_KEY is missing" in r.stdout,
              f"(exit {r.returncode})")
    except Exception as e:
        check(f"missing-key guard ({e})", False)
    print(f"SELF-TEST: {'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(run_bot())
