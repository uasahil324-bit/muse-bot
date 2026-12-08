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

KEYS: GROQ_API_KEY comes from GitHub Secrets (workflow env). It is
NEVER written to any file. If GROQ_API_KEY is missing the run fails
fast with a clear message instead of dying halfway through script
generation. PIXABAY_API_KEY is NO LONGER USED (3D illustrations only
— no stock photos; the old secret is ignored if present). HF_TOKEN is
OPTIONAL and OFF by default (Hugging Face image fallback — only used
when HF_IMAGE_ENABLED=1 is also set; see src/bot_part2.py).

Usage:
    GROQ_API_KEY=... python3 run_github.py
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


# Scheduled runs pick the channel from the UTC hour (9 runs/day:
# 3 Loss Leader + 3 Chat Stories + 3 It Happened To Me), ALL made in
# the early morning so Sahil always has the full day's videos ready
# BEFORE the first posting time (user: "time se pehle 3 video ready
# ho mere paas hmesha"). Loss Leader batch first (05/06/07 UTC),
# then the Chat Stories batch (08/09/10 UTC), then the Relationship
# Stories batch (11/12/13 UTC) — the three channels stay separate.
# All 9 videos are ready by ~08:15 ET (the 13:00 UTC run finishes
# ~13:08-13:25 UTC = 08:08-08:25 ET, so ~08:15 ET typically and
# ~08:25 ET at the latest if a run is slow), before the 09:00 ET
# first It Happened To Me post. Manual dispatch
# (workflow_dispatch) uses the channel the user picked in the
# Actions tab. What IF Only stays hand-made and is never on the
# schedule.
SCHEDULE_CHANNELS = {5: "loss-leader", 6: "loss-leader",
                     7: "loss-leader", 8: "chat-stories",
                     9: "chat-stories", 10: "chat-stories",
                     11: "relationship-stories",
                     12: "relationship-stories",
                     13: "relationship-stories"}

# Scheduled-run durations (seconds). Relationship Stories Shorts are
# 45-60s (median 57s for the niche) — longer than the 30s default
# the other two channels use. Applies to SCHEDULED runs only; manual
# dispatch uses the DURATION_S input (default 30).
SCHEDULE_DURATIONS = {"loss-leader": 30, "chat-stories": 30,
                      "relationship-stories": 50}

def channel_for_schedule_hour(hour):
    """UTC hour -> channel for scheduled runs. Unknown hours fall back
    to Loss Leader (never crash on an unexpected hour)."""
    try:
        return SCHEDULE_CHANNELS.get(int(hour), "loss-leader")
    except Exception:
        return "loss-leader"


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
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    if event == "schedule":
        # scheduled run: channel comes from the UTC hour, not the
        # workflow default (the workflow passes 'loss-leader' for
        # scheduled runs too, but the hour map overrides it)
        hour = time.gmtime().tm_hour
        channel = channel_for_schedule_hour(hour)
        log(f"Scheduled run (UTC {hour:02d}:00) -> channel={channel}")
    else:
        channel = os.environ.get("CHANNEL", "what-if-only").strip() or "what-if-only"
        if event:
            log(f"Manual run ({event}) -> channel={channel}")
    topic = os.environ.get("TOPIC", "").strip()
    try:
        duration_s = int(os.environ.get("DURATION_S", "30"))
    except ValueError:
        duration_s = 30
    if event == "schedule":
        # Scheduled runs use the per-channel duration: the workflow
        # passes DURATION_S=30 for every scheduled run, so the map
        # overrides it here (Relationship Stories Shorts are 45-60s).
        duration_s = SCHEDULE_DURATIONS.get(channel, 30)
        log(f"Scheduled duration for {channel}: {duration_s}s")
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
        print("NOTE: PIXABAY_API_KEY is not set — fine, it is no longer "
              "used (3D illustrations only, no stock photos).",
              flush=True)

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
                            "the-forgotten-version", "chat-stories",
                            "relationship-stories"},
              f"({sum(len(v) for v in bank.values())} topics)")
        check("relationship-stories bank has 15 topics incl. the approved first topic",
              len(bank.get("relationship-stories", [])) == 15
              and bank["relationship-stories"][0].startswith(
                  "My mother-in-law sold my $500,000 house"))
        m2 = re.search(r"TOPIC_BANK = \{.*?\n\}\n", src, re.S)
        ns2 = {}
        exec(m2.group(0), ns2)
        check("bot's built-in bank matches topics.json",
              ns2.get("TOPIC_BANK") == bank)
        check("research_topic + pick_topic_auto defined in bot",
              "def research_topic(" in src
              and "def pick_topic_auto(" in src
              and "def _topic_is_duplicate(" in src)
        check("chat-stories profile + render defined in bot",
              '"chat-stories"' in src
              and "CHAT_CHARACTERS = {" in src
              and "def render_chat_video(" in src
              and "def run_chat_bot(" in src
              and "def _synth_chat_kokoro(" in src)
        check("relationship-stories profile defined in bot",
              '"relationship-stories"' in src
              and '"It Happened To Me"' in src
              and '"@ItHappenedToMe"' in src
              and 'kokoro_voice": "af_bella"' in src
              and 'callout_back": "8A1538"' in src
              and 'callout_border_style": 3' in src
              and '"n_scenes": 10' in src)
        check("relationship-stories research prompt + bank in bot",
              '"relationship-stories": (' in src
              and '"relationship-stories": [' in src
              and "My mother-in-law sold my $500,000 house" in src)
        check("Kokoro voice comes from the profile (not hardcoded am_adam)",
              'prof.get("kokoro_voice", "am_adam")' in src
              and 'prof.get("kokoro_speed", 1.0)' in src)
        check("burgundy-box callout renderer present in part3",
              "callout_border_style" in src
              and "callout_back" in src
              and "callout_primary" in src)
        check("no fictional/dramatized disclaimer anywhere in the bot",
              "dramatized for entertainment" not in src.lower()
              and "fictional and dramatized" not in src.lower()
              and "this story is fictional" not in src.lower())
        yml = open(os.path.join(HERE, ".github", "workflows",
                                "bot.yml")).read()
        check("workflow cron is the 9-run morning batch",
              '"0 5,6,7,8,9,10,11,12,13 * * *"' in yml)
        check("workflow manual choices include relationship-stories",
              "relationship-stories" in yml)
        check("schedule durations: relationship-stories = 50s",
              SCHEDULE_DURATIONS.get("relationship-stories") == 50
              and SCHEDULE_DURATIONS.get("loss-leader") == 30
              and SCHEDULE_DURATIONS.get("chat-stories") == 30)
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
    # 5. 3D-only image chain + motion + QC gate present; no stock/Pollinations
    try:
        check("no stock image code (pixabay/wikimedia/pollinations)",
              "def pixabay_image(" not in src
              and "def wikimedia_image(" not in src
              and "def pollinations_image(" not in src
              and "pixabay_image(" not in src
              and "wikimedia_image(" not in src
              and "pollinations_image(" not in src,
              "(any call would ship stock/watermarked images)")
        check("perchance client + HF optional + placeholder + CLIP present",
              "def _perchance_attempt(" in src
              and "def perchance_image(" in src
              and "def hf_image(" in src
              and "HF_IMAGE_ENABLED" in src
              and "def placeholder_image(" in src
              and "def clip_check_images(" in src
              and "def _clip_score(" in src)
        check("motion renderer + QC gate + callouts present",
              "def render_shot_pil(" in src
              and "def qc_video(" in src
              and "shake_times" in src
              and "Style: Callout" in src
              and "def placeholder_summary(" in src)
        check("chat cast is 7 objects (no Boss/Mom, Hair Dryer in)",
              '"Boss":' not in src and '"Mom":' not in src
              and '"Coffee"' in src and '"AirPods"' in src
              and '"Hair Dryer"' in src and "hairdryer.png" in src
              and "af_heart" in src and "af_sky" in src
              and "am_puck" in src)
        reqs = open(os.path.join(HERE, "requirements-github.txt")).read()
        check("requirements: transformers in, perchance out",
              "transformers" in reqs
              and "\nperchance\n" not in "\n" + reqs + "\n")
        check("schedule hour map: 3 Loss Leader + 3 Chat Stories + 3 Relationship Stories (morning batch)",
              channel_for_schedule_hour(5) == "loss-leader"
              and channel_for_schedule_hour(6) == "loss-leader"
              and channel_for_schedule_hour(7) == "loss-leader"
              and channel_for_schedule_hour(8) == "chat-stories"
              and channel_for_schedule_hour(9) == "chat-stories"
              and channel_for_schedule_hour(10) == "chat-stories"
              and channel_for_schedule_hour(11) == "relationship-stories"
              and channel_for_schedule_hour(12) == "relationship-stories"
              and channel_for_schedule_hour(13) == "relationship-stories"
              and channel_for_schedule_hour(3) == "loss-leader")
    except Exception as e:
        check(f"chain/motion/QC checks ({e})", False)
    # 6. QC gate simulation: a good video must PASS; a frozen silent
    #    video and a jammed-captions video must FAIL. Synthesizes
    #    tiny videos with ffmpeg (available on the runner).
    try:
        import subprocess as _sp
        import tempfile
        tmp = tempfile.mkdtemp(prefix="qc-sim-")
        # load part3 functions with stubs (no bot run)
        p3 = open(os.path.join(HERE, "src", "bot_part3.py")).read()
        p3 = p3.replace("RESULT = run_bot()", "# RESULT stripped for test")
        ns = {"__name__": "qc_sim", "OUT": tmp}
        ns["log"] = lambda m: print(f"    [qc-sim] {m}")

        def _run(cmd, check=True):
            r = _sp.run(cmd, shell=True, capture_output=True, text=True)
            if check and r.returncode != 0:
                raise RuntimeError(
                    f"CMD FAILED: {cmd}\n{r.stdout}\n{r.stderr}")
            return r
        ns["run"] = _run

        def _ffprobe_dur(path):
            r = _run(f'ffprobe -v error -show_entries format=duration '
                     f'-of default=noprint_wrappers=1:nokey=1 "{path}"',
                     check=False)
            try:
                return float(r.stdout.strip())
            except Exception:
                return 0.0
        ns["ffprobe_duration"] = _ffprobe_dur
        exec(compile(p3, "bot_part3.py", "exec"), ns)
        qc_video = ns["qc_video"]
        build_ass = ns["build_ass"]
        prof = {"width": 1080, "height": 1920, "fps": 30,
                "kind": "shorts", "caption_font": "Anton",
                "caption_size": 84, "caption_primary": "FFFFFF",
                "caption_secondary": "FFD21F", "caption_outline": 7,
                "caption_align": 8, "caption_margin_v": 220}

        def _mk(name):
            return os.path.join(tmp, name)
        # --- good video: moving frames + audible audio + voice lead-in
        good = _mk("good.mp4")
        voice = _mk("voice.wav")
        _sp.run(f'ffmpeg -y -v error -f lavfi -i '
                f'"sine=frequency=440:duration=2.75" -af '
                f'"adelay=250|250,volume=0.5" "{voice}"', shell=True,
                check=True)
        _sp.run(f'ffmpeg -y -v error -f lavfi '
                f'-i testsrc2=size=1080x1920:rate=30:duration=3 '
                f'-f lavfi -i "sine=frequency=440:duration=3" '
                f'-af volume=0.5 -shortest -c:v libx264 -pix_fmt yuv420p '
                f'-c:a aac "{good}"', shell=True, check=True)
        # ASS via the real build_ass (also proves callouts exist)
        nar = "hello world this is a test of the captions here now"
        script = {"scenes": [{"narration": nar, "emphasis": ["test"]}]}
        words = [{"text": w, "start": i * 0.3, "end": (i + 1) * 0.3}
                 for i, w in enumerate(nar.split())]
        ass = _mk("good.ass")
        build_ass(words, [(0.0, 3.0)], script, prof, ass)
        ass_txt = open(ass).read()
        check("build_ass emits impact callout for emphasis word",
              "Callout" in ass_txt and "TEST" in ass_txt)
        # --- relationship-stories captions: white words + gold
        #     emphasis, burgundy-box callouts (white text on a solid
        #     burgundy box — never plain burgundy text, unreadable
        #     on dark scenes) ---
        rel_prof = dict(prof)
        rel_prof.update({"caption_size": 88,
                         "callout_primary": "FFFFFF",
                         "callout_back": "8A1538",
                         "callout_border_style": 3,
                         "callout_outline": 10})
        ass_rel = _mk("rel.ass")
        build_ass(words, [(0.0, 3.0)], script, rel_prof, ass_rel)
        ass_rel_txt = open(ass_rel).read()
        check("relationship captions: white words + gold emphasis",
              "Style: Cap,Anton,88,&H00FFFFFF,&H001FD2FF"
              in ass_rel_txt)
        check("relationship callout: white text on burgundy box",
              "&H0038158A" in ass_rel_txt
              and "Style: Callout,Anton,130,&H00FFFFFF" in ass_rel_txt
              and ",3,10,0,5," in ass_rel_txt)
        # --- twist freeze: the last shot of a "twist" scene holds its
        #     final frame for 0.7s (retention beat), others don't ---
        tw_script = {"scenes": [
            {"narration": "one two three four five six seven eight",
             "emphasis": [], "transition": "fade", "sfx": "whoosh",
             "overlay": ""},
            {"narration": "nine ten eleven twelve thirteen fourteen",
             "emphasis": [], "transition": "fade", "sfx": "whoosh",
             "overlay": "", "twist": True}]}
        tw_words = [{"text": w, "start": i * 0.3, "end": (i + 1) * 0.3}
                    for i, w in enumerate(
                        "one two three four five six seven eight "
                        "nine ten eleven twelve thirteen fourteen".split())]
        tw_timings = [(0.0, 2.4), (2.4, 4.2)]
        tw_shots = ns["plan_shots"](tw_script, tw_words, tw_timings, prof)
        tw_last = [s for s in tw_shots if s["scene"] == 1]
        check("twist scene's last shot freezes 0.7s (others don't)",
              bool(tw_last) and tw_last[-1].get("freeze_s") == 0.7
              and all(s.get("freeze_s", 0.0) == 0.0
                      for s in tw_shots if s["scene"] == 0))
        thumb = _mk("thumb.jpg")
        _sp.run(f'ffmpeg -y -v error -i "{good}" -frames:v 1 '
                f'"{thumb}"', shell=True, check=True)
        pack = _mk("pack.txt")
        open(pack, "w").write("TITLE: test\n")
        ok, reasons = qc_video(good, 3.0, thumb, pack, prof,
                               ass_path=ass, voice_wav=voice)
        check("QC gate PASSES a good video", ok, f"({reasons})")
        # --- bad video 1: frozen + silent ---
        bad1 = _mk("frozen.mp4")
        _sp.run(f'ffmpeg -y -v error -f lavfi '
                f'-i color=c=blue:size=1080x1920:rate=30:duration=3 '
                f'-c:v libx264 -pix_fmt yuv420p "{bad1}"', shell=True,
                check=True)
        ok1, reasons1 = qc_video(bad1, 3.0, thumb, pack, prof,
                                 ass_path=None, voice_wav=None)
        check("QC gate FAILS a frozen silent video", not ok1,
              f"({reasons1})")
        # --- bad video 2: jammed captions ---
        ass2 = _mk("jammed.ass")
        open(ass2, "w").write(
            "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\n"
            "PlayResY: 1920\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, "
            "PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
            "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
            "MarginL, MarginR, MarginV, Encoding\n"
            "Style: Cap,Anton,84,&H00FFFFFF,&H001FFFD2,&H00000000,"
            "&H00000000,1,0,0,0,100,100,0,0,1,7,0,8,20,20,220,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, "
            "MarginR, MarginV, Effect, Text\n"
            "Dialogue: 0,0:00:00.25,0:00:02.95,Cap,,0,0,0,,"
            "{\\k30}supercalifragilisticexpialidociousjammedwordshere \n")
        ok2, reasons2 = qc_video(good, 3.0, thumb, pack, prof,
                                 ass_path=ass2, voice_wav=voice)
        check("QC gate FAILS jammed captions", not ok2,
              f"({reasons2})")
    except Exception as e:
        check(f"QC sim ({type(e).__name__}: {str(e)[:200]})", False)
    # 7. Voice-tail fix: the xfade used to eat one transition overlap
    #    per cut (~4s per Short), truncating the debate + "Tomorrow..."
    #    tease. Each shot is now rendered longer by its outgoing
    #    transition, so the video lands on the planned visible
    #    timeline and the voice survives.
    try:
        import subprocess as _sp7
        import tempfile as _tf7
        tmp7 = _tf7.mkdtemp(prefix="tail-sim-")
        p3b = open(os.path.join(HERE, "src", "bot_part3.py")).read()
        p3b = p3b.replace("RESULT = run_bot()", "# RESULT stripped")
        ns7 = {"__name__": "tail_sim", "OUT": tmp7}
        ns7["log"] = lambda m: print(f"    [tail-sim] {m}")

        def _run7(cmd, check=True):
            r = _sp7.run(cmd, shell=True, capture_output=True, text=True)
            if check and r.returncode != 0:
                raise RuntimeError(
                    f"CMD FAILED: {cmd}\n{r.stdout}\n{r.stderr}")
            return r
        ns7["run"] = _run7

        def _dur7(path):
            r = _run7(f'ffprobe -v error -show_entries format=duration '
                      f'-of default=noprint_wrappers=1:nokey=1 "{path}"',
                      check=False)
            try:
                return float(r.stdout.strip())
            except Exception:
                return 0.0
        ns7["ffprobe_duration"] = _dur7
        exec(compile(p3b, "bot_part3.py", "exec"), ns7)
        render_pil = ns7["render_shot_pil"]
        concat_xf = ns7["concat_xfade"]
        qc7 = ns7["qc_video"]
        xf7 = ns7["XFADE"]
        # 7 distinct textured images (one hue per shot) so frames are
        # distinguishable and non-frozen.
        from PIL import Image as _Im7, ImageDraw as _Dr7
        _hues = [(200, 40, 50), (40, 170, 60), (40, 80, 200),
                 (200, 160, 40), (150, 60, 180), (40, 180, 180),
                 (220, 120, 40)]
        _imgs = []
        for _i, _c in enumerate(_hues):
            _im = _Im7.new("RGB", (1080, 1920))
            _d = _Dr7.Draw(_im)
            for _y in range(1920):
                _t = _y / 1920
                _d.line([(0, _y), (1080, _y)],
                        fill=(int(_c[0] * (1 - _t * 0.5)),
                              int(_c[1] * (1 - _t * 0.5)),
                              int(_c[2] * (1 - _t * 0.5))))
            _by = 300 + (_i * 173) % 1100
            _d.rectangle([80, _by, 1000, _by + 110], fill=(240, 210, 90))
            _d.ellipse([420, 750, 660, 990], fill=(245, 235, 210))
            _p = os.path.join(tmp7, f"scene_{_i}.jpg")
            _im.save(_p, quality=90)
            _imgs.append(_p)
        # 7 shots x 1.0s, all "fade" (0.40s overlap each) -> the OLD
        # code lost 6 x 0.40 = 2.4s of voice; the fix must keep it.
        _durs = [1.0] * 7
        _trans = ["fade"] * 6
        _shots = []
        for _i in range(7):
            _shots.append({"scene": _i, "start": float(_i), "dur": 1.0,
                           "motion": "zin", "transition": "fade",
                           "shake_times": [], "pulse": (_i == 0),
                           "jumpcut": False, "whip_in": False,
                           "freeze_s": 0.0})
        _files, _rdurs = [], []
        for _i, _sh in enumerate(_shots):
            _fp = os.path.join(tmp7, f"shot_{_i:02d}.mp4")
            _out_td = (xf7.get(_shots[_i + 1]["transition"],
                               ("fade", 0.40))[1]
                       if _i + 1 < 7 else 0.0)
            render_pil(_imgs[_i], _sh, _sh["dur"], 1080, 1920, 30, _fp,
                       extra_s=_out_td)
            _files.append(_fp)
            _rdurs.append(_sh["dur"] + _out_td)
        _fixed = os.path.join(tmp7, "fixed.mp4")
        concat_xf(_files, _trans, _rdurs, _fixed)
        _vd = _dur7(_fixed)
        check("voice-tail fix: video duration == visible timeline "
              "(7.0s, not 4.6s truncated)",
              abs(_vd - 7.0) < 0.15, f"(video {_vd:.2f}s)")
        # alignment: a frame in the middle of shot 3's visible window
        # ([3.0, 4.0]s) must show shot 3's image, not a neighbour's.
        def _frame7(mp4, t, out_png):
            _sp7.run(f'ffmpeg -y -v error -ss {t:.3f} -i "{mp4}" '
                     f'-frames:v 1 "{out_png}"', shell=True, check=True)
            return _Im7.open(out_png).convert("L").resize((160, 90))
        import numpy as _np7
        _fr = _frame7(_fixed, 3.5, os.path.join(tmp7, "f35.png"))
        _fa = _np7.asarray(_fr, dtype=float)
        _diffs = []
        for _j in range(7):
            _src = _np7.asarray(
                _Im7.open(_imgs[_j]).convert("L").resize((160, 90)),
                dtype=float)
            _diffs.append(float(_np7.mean(_np7.abs(_fa - _src))))
        _best = min(range(7), key=lambda j: _diffs[j])
        check("shot content aligned to voice (frame at 3.5s is shot 3)",
              _best == 3, f"(closest shot {_best}, diffs "
              f"{[round(d, 1) for d in _diffs]})")
        # QC on the fixed video (muxed with a tone) must PASS with
        # expected = voice duration (7.0s).
        _tone = os.path.join(tmp7, "tone.m4a")
        _sp7.run(f'ffmpeg -y -v error -f lavfi -i '
                 f'"sine=frequency=440:duration=7" -af volume=0.5 '
                 f'-c:a aac "{_tone}"', shell=True, check=True)
        _mux = os.path.join(tmp7, "muxed.mp4")
        _sp7.run(f'ffmpeg -y -v error -i "{_fixed}" -i "{_tone}" '
                 f'-map 0:v -map 1:a -t 7.0 -c:v libx264 -pix_fmt yuv420p '
                 f'-c:a aac "{_mux}"', shell=True, check=True)
        _th7 = os.path.join(tmp7, "thumb.jpg")
        _sp7.run(f'ffmpeg -y -v error -i "{_mux}" -frames:v 1 "{_th7}"',
                 shell=True, check=True)
        _pk7 = os.path.join(tmp7, "pack.txt")
        open(_pk7, "w").write("TITLE: test\n")
        _prof7 = {"width": 1080, "height": 1920, "fps": 30,
                  "kind": "shorts"}
        _ok7, _rs7 = qc7(_mux, 7.0, _th7, _pk7, _prof7)
        check("QC PASSES the fixed video (video == voice duration)",
              _ok7, f"({_rs7})")
        # QC must FAIL a video 2.4s shorter than the voice (the old
        # truncation): same files, old-style concat (visible durs, no
        # tails) -> 4.6s video vs 7.0s expected.
        _old = os.path.join(tmp7, "old.mp4")
        concat_xf(_files, _trans, _durs, _old)
        _od = _dur7(_old)
        _ok8, _rs8 = qc7(_old, 7.0, _th7, _pk7, _prof7)
        check("QC FAILS a truncated video (old xfade behaviour)",
              (not _ok8) and "duration within +/-2s" in _rs8,
              f"(old video {_od:.2f}s vs 7.0s, reasons {_rs8})")
    except Exception as e:
        check(f"voice-tail sim ({type(e).__name__}: {str(e)[:200]})",
              False)
    # 8. HF image wiring: HF first when enabled, Perchance fallback,
    #    HF-off behaviour unchanged (no token -> no HF calls at all).
    try:
        p2 = open(os.path.join(HERE, "src", "bot_part2.py")).read()
        _fetch = p2[p2.index("def fetch_scene_image"):]
        check("HF is tried BEFORE Perchance in fetch_scene_image",
              _fetch.index("hf_image(prompt")
              < _fetch.index("perchance_image(prompt"))
        check("HF request asks for vertical/landscape size",
              '"parameters": {"width": w, "height": h}' in p2)
        _wf = open(os.path.join(
            HERE, ".github", "workflows", "bot.yml")).read()
        check("workflow passes HF_TOKEN (empty when secret missing) "
              "and enables HF",
              "HF_TOKEN: ${{ secrets.HF_TOKEN }}" in _wf
              and 'HF_IMAGE_ENABLED: "1"' in _wf)
        for _b in ("build_single.py", "build_notebook.py"):
            _bt = open(os.path.join(HERE, _b)).read()
            check(f"{_b} reads HF_TOKEN from Colab Secrets",
                  '"HF_TOKEN"' in _bt and "HF_IMAGE_ENABLED" in _bt)
        # functional: exec part2 with a stubbed requests module.
        import types as _ty8
        import tempfile as _tf8
        tmp8 = _tf8.mkdtemp(prefix="hf-sim-")
        os.makedirs(os.path.join(tmp8, "img"), exist_ok=True)
        # fake JPEG: gradient + noise, >15KB so it validates.
        from PIL import Image as _Im8
        _fj = _Im8.effect_noise((512, 896), 64).convert("RGB")
        _fb = bytearray()
        import io as _io8
        _buf = _io8.BytesIO()
        _fj.save(_buf, "JPEG", quality=90)
        _fb = _buf.getvalue()
        assert len(_fb) > 15000, f"fake JPEG too small: {len(_fb)}"

        class _Resp8:
            def __init__(self, status, content):
                self.status_code = status
                self.headers = {"content-type": "image/jpeg"}
                self.content = content
        _calls8 = []

        def _fake_post(url, headers=None, json=None, timeout=None):
            _calls8.append({"url": url, "json": json,
                            "auth": (headers or {}).get("Authorization",
                                                        "")})
            return _Resp8(200, bytes(_fb))
        _fake_req = _ty8.ModuleType("requests")
        _fake_req.post = _fake_post
        _real_req = sys.modules.get("requests")
        sys.modules["requests"] = _fake_req
        try:
            # --- HF OFF (no token, no flag): no HTTP calls at all ---
            for _k in ("HF_TOKEN", "HF_IMAGE_ENABLED"):
                os.environ.pop(_k, None)
            ns8 = {"__name__": "hf_sim_off", "OUT": tmp8,
                   "log": lambda m: None}
            exec(compile(p2, "bot_part2.py", "exec"), ns8)
            check("HF off: hf_image returns False, makes no HTTP call",
                  ns8["hf_image"]("test prompt",
                                  os.path.join(tmp8, "off.jpg"),
                                  vertical=True) is False
                  and not _calls8 and ns8["HF_ENABLED"] is False)
            # --- HF ON: FLUX first, right size, token sent ---
            os.environ["HF_TOKEN"] = "hf_test_token"
            os.environ["HF_IMAGE_ENABLED"] = "1"
            ns8b = {"__name__": "hf_sim_on", "OUT": tmp8,
                    "log": lambda m: None}
            exec(compile(p2, "bot_part2.py", "exec"), ns8b)
            _out8 = os.path.join(tmp8, "hf.jpg")
            _ok8b = ns8b["hf_image"]("a house with a SOLD sign",
                                     _out8, vertical=True)
            check("HF on: image returned, FLUX called with 512x896 "
                  "and Bearer token",
                  _ok8b and os.path.exists(_out8)
                  and len(_calls8) == 1
                  and "FLUX.1-schnell" in _calls8[0]["url"]
                  and _calls8[0]["json"]["parameters"]
                  == {"width": 512, "height": 896}
                  and _calls8[0]["auth"] == "Bearer hf_test_token")
            # --- HF on, landscape: 896x512; chain uses HF first ---
            ns8b["_USED_IMAGE_HASHES"].clear()
            _calls8.clear()
            _prof8 = {"image_style": "3D Pixar style, dramatic lighting"}
            _sc8 = {"image_prompt": "a house with a SOLD sign",
                    "narration": "test narration here"}
            _res8 = ns8b["fetch_scene_image"](
                0, _sc8, _prof8, False, 1920, 1080)
            check("fetch_scene_image uses HF first (landscape 896x512)",
                  os.path.exists(_res8) and len(_calls8) >= 1
                  and "FLUX.1-schnell" in _calls8[0]["url"]
                  and _calls8[0]["json"]["parameters"]
                  == {"width": 896, "height": 512})
        finally:
            if _real_req is not None:
                sys.modules["requests"] = _real_req
            else:
                sys.modules.pop("requests", None)
            for _k in ("HF_TOKEN", "HF_IMAGE_ENABLED"):
                os.environ.pop(_k, None)
    except Exception as e:
        check(f"HF sim ({type(e).__name__}: {str(e)[:200]})", False)
    print(f"SELF-TEST: {'ALL PASS' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(run_bot())
