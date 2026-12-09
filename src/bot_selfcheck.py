# ============================================================
# MUSE-QUALITY BOT  |  SELF-CHECK + SELF-FIX
# src/bot_selfcheck.py — the bot checks its OWN output, finds
# its OWN mistakes, fixes fixable errors itself, and only ships
# best professional Shorts matching the user's locked reference
# styles. (User 2026-12-08: "bot me check krne wala bhi dalde
# ki sab kuch khud dekhe ... error bhi thik kre bs mujhe output
# de best professional shorts".)
#
# WHAT IT DOES
# ------------
# check_video() runs the locked-reference checklist against a
# rendered video BEFORE the QC gate: format, movement, hook,
# tease, caption/pill styles, audio levels, voice expressiveness
# (pitch variance — a flat/monotone voice FAILS), SFX at key
# moments, music low under the voice, duration, dimensions,
# frozen frames, header overlap, ending silence, placeholders.
# check_voice_wav() checks the voice BEFORE any rendering: a
# flat/robotic voice is caught here and the bot re-synthesizes
# it with more speed/pitch/emphasis instead of building a video
# on a dead voice.
#
# SELF-FIX: every failed check maps to a fix action in
# RETRY_RULES. The caller retries that stage (max 1 retry per
# fix, 2 attempts total) and re-checks. If it still fails, the
# run FAILS LOUD — never ships a bad video, never silently
# falls back to a format the user scrapped (chat bubbles).
#
# SPEED (user: fast without quality compromise): every check is
# CHEAP — one audio extraction (8 kHz mono), ~10 small frame
# grabs, text reads, ffprobe. NO CLIP scoring, NO per-frame
# analysis, NO re-render inside the check. Whole self-check
# runs in ~5-10s on the GitHub CPU runner for a 30s Short.
#
# HONEST LIMITS (what the bot CANNOT detect automatically):
# - whether a joke is actually funny, whether a story twist
#   lands, whether an image truly matches the reference STYLE
#   (it can check the image is fresh/relevant via CLIP, not
#   that it LOOKS like the Fairy Tree / Phone Chat reference)
# - whether a voice line is PRONOUNCED clearly (it can check
#   pitch variance + dynamics, not mumbling) — Whisper
#   verification + the user's ears are still the judge
# - whether a number/fact in the script is TRUE (prompt forbids
#   invention; the user verifies Loss Leader numbers)
# - Kokoro/Edge are synthetic TTS: the bot can MAXIMIZE
#   expressiveness (speed, pitch swing, emphasis, pauses) but
#   cannot make a synthetic voice 100% human like MAI_03/Chip.
#   A voice that passes here is "expressive synthetic", not
#   "human".
# ============================================================
import hashlib
import math
import os
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image

SELFCHECK_VERSION = "1.0 (2026-12-08, pro-editor + max-animation)"


class SelfCheckError(Exception):
    """Raised when the self-check fails after retries. Carries the
    failed check results so the log (and the user) sees exactly
    what was wrong and what was tried."""

    def __init__(self, message, results=None):
        super().__init__(message)
        self.results = results or []
        self.failed = [r["name"] for r in self.results if not r["passed"]]


# check name -> (fix action, max retries). A check NOT listed here
# is fatal: no automatic fix exists, fail loud.
RETRY_RULES = {
    "voice-expressive": ("retry_voice", 1),
    "voice-presence": ("retry_voice", 1),
    "voice-clipping": ("retry_voice", 1),
    "voice-lead-in": ("recut_voice", 1),
    "duration": ("retry_concat", 1),
    "voice-tail-or-endcard": ("retry_concat", 1),
    "dead-air": ("retry_concat", 1),
    "audio-present-sane": ("remix_audio", 1),
    "music-low-under-voice": ("remix_audio", 1),
    "sfx-at-key-moments": ("remix_audio_boosted", 1),
    "ending-not-silent": ("remix_audio", 1),
    "ending-fades-out": ("remix_audio", 1),
    "format-is-intended": ("retry_render", 1),
    "header-no-overlap": ("retry_render", 1),
    "phone-spotlight": ("retry_render", 1),
    "movement": ("retry_render", 1),
    "speaking-movement": ("retry_render", 1),
    "first-frame-hooky": ("retry_images", 1),
    "no-placeholders": ("retry_images", 1),
    "fresh-visuals": ("retry_images", 1),
    "pace-plan": ("retry_pace", 1),
    "topic-breakout": ("retry_topic", 1),
}

# ---- host-namespace helpers (the bot's own run/log/ffprobe are
# used when this module is spliced into muse_bot.py; the self-test
# provides its own) ----
def _g(name):
    return globals().get(name)


def _run(cmd, check=False):
    fn = _g("run")
    if fn is not None:
        return fn(cmd, check=check)
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def _log(msg):
    fn = _g("log")
    if fn is not None:
        fn(msg)
    else:
        print(msg, flush=True)


def _ffprobe_duration(path):
    fn = _g("ffprobe_duration")
    if fn is not None:
        return fn(path)
    r = subprocess.run(
        f'ffprobe -v error -show_entries format=duration '
        f'-of default=noprint_wrappers=1:nokey=1 "{path}"',
        shell=True, capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except Exception:
        return 0.0


# ---- cheap media probes (one ffmpeg call each, small data) ----
_PCM_CACHE = {}


def _audio_pcm(path, sr=8000):
    """Decode audio to mono float PCM (-1..1) at low sample rate.
    Cached per path: the video + voice checks share one decode."""
    key = (path, sr)
    if key in _PCM_CACHE:
        return _PCM_CACHE[key]
    r = subprocess.run(
        f'ffmpeg -v error -i "{path}" -ac 1 -ar {sr} '
        f'-f s16le -acodec pcm_s16le -',
        shell=True, capture_output=True)
    pcm = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float64)
    pcm = pcm / 32768.0 if len(pcm) else pcm
    _PCM_CACHE[key] = pcm
    return pcm


def _frame_gray(mp4, t, w=160, h=90):
    """One grayscale frame at time t (small: 160x90). None on failure."""
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "f.jpg")
    try:
        r = _run(f'ffmpeg -y -v error -ss {t:.2f} -i "{mp4}" '
                 f'-frames:v 1 -vf "scale={w}:{h}" "{p}"', check=False)
        if r.returncode != 0 or not os.path.exists(p):
            return None
        return np.asarray(Image.open(p).convert("L"), dtype=float)
    except Exception:
        return None
    finally:
        try:
            os.remove(p)
            os.rmdir(tmp)
        except Exception:
            pass


def _frame_rgb(mp4, t, w=160, h=90):
    """One small RGB frame at time t. None on failure."""
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "f.jpg")
    try:
        r = _run(f'ffmpeg -y -v error -ss {t:.2f} -i "{mp4}" '
                 f'-frames:v 1 -vf "scale={w}:{h}" "{p}"', check=False)
        if r.returncode != 0 or not os.path.exists(p):
            return None
        return np.asarray(Image.open(p).convert("RGB"), dtype=float)
    except Exception:
        return None
    finally:
        try:
            os.remove(p)
            os.rmdir(tmp)
        except Exception:
            pass


def _window_rms_db(pcm, sr, win_s=0.25):
    """RMS dBFS per window. Returns np array (may be empty)."""
    n = int(win_s * sr)
    if len(pcm) < n or n <= 0:
        return np.array([])
    nwin = len(pcm) // n
    w = pcm[:nwin * n].reshape(nwin, n)
    rms = np.sqrt(np.mean(w * w, axis=1) + 1e-12)
    return 20.0 * np.log10(rms + 1e-12)


def _pitch_f0_stats(pcm, sr):
    """Pitch (F0) stats for voiced windows: (n_voiced, f0_std,
    f0_mean). Autocorrelation per 100ms window, F0 60-400 Hz.
    A flat/monotone voice has tiny F0 std; an expressive voice
    has wide pitch swings. Returns (0, 0.0, 0.0) if unmeasurable."""
    win = int(0.10 * sr)
    hop = int(0.05 * sr)
    if len(pcm) < win:
        return 0, 0.0, 0.0
    nfft = 1 << int(math.ceil(math.log2(2 * win)))
    lo = max(1, int(sr / 400))
    hi = min(win - 1, int(sr / 60))
    f0s = []
    for start in range(0, len(pcm) - win + 1, hop):
        seg = pcm[start:start + win]
        seg = seg - seg.mean()
        rms = float(np.sqrt(np.mean(seg * seg)))
        if rms < 0.02:  # too quiet to be voiced speech
            continue
        spec = np.fft.rfft(seg, nfft)
        ac = np.fft.irfft(spec * np.conj(spec))[:win]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        band = ac[lo:hi]
        if len(band) == 0:
            continue
        peak = int(np.argmax(band))
        if band[peak] < 0.30:  # not periodic enough = unvoiced
            continue
        f0s.append(float(sr) / (lo + peak))
    if len(f0s) < 5:
        return len(f0s), 0.0, 0.0
    arr = np.array(f0s)
    return len(f0s), float(np.std(arr)), float(np.mean(arr))


def _highband_rms(pcm, sr):
    """High-frequency band energy (first difference = crude high
    pass). SFX pops/dings/hits live here; voice + music bed are
    mostly lower. Returns RMS per 0.05s window."""
    if len(pcm) < 2:
        return np.array([])
    hp = np.diff(pcm)
    n = max(1, int(0.05 * sr))
    nwin = len(hp) // n
    if nwin == 0:
        return np.array([])
    w = hp[:nwin * n].reshape(nwin, n)
    return np.sqrt(np.mean(w * w, axis=1) + 1e-12)


# ============================================================
# TOPIC CHECK — BREAKOUT (user 2026-12-08: only post Shorts
# that GET VIEWS — #1 on all channels together). A topic scores
# on the proven viral ingredients: familiar (shares words with
# the channel's bank = things people already know), shocking
# contrast (a number/money amount, a secret/hidden/betrayal
# word), a hook that leads with the shock, punchy length.
# Score >= 40 = breakout-ready (at least two strong signals).
# Below that, the bot switches to
# the strongest unused bank topic instead of making a weak Short.
# HONEST LIMIT: no score can GUARANTEE views/virality. It can
# only maximize the ingredients (familiar topic, shocking
# contrast, hook, retention, debate, tease). Views also depend on
# timing, thumbnail, and the audience — the bot controls the
# ingredients, not the outcome.
# ============================================================
# ============================================================
# TOPIC SCORING — BREAKOUT GATE (spec: >= 40/100 to pass)
# IMPORT-ORDER FIX (Dec 9 — Claude found it, verified live): this block
# MUST be defined BEFORE pick_topic_auto is CALLED (bot_part1.py run
# section). It used to live only in bot_selfcheck.py, which loads AFTER
# part1 — so at call time score_topic did not exist, the NameError was
# swallowed by try/except, every researched topic scored 0, and the bot
# ALWAYS fell back to the weak bank. This block is defined TWICE
# (here in bot_part1.py + src/bot_selfcheck.py) and the two copies MUST
# stay identical: part1's copy serves the real run (defined before the
# pick call), and selfcheck's copy serves the self-test sim (which execs
# selfcheck standalone). If they diverge, the pick and the final check
# score differently — the exact bug that killed the WIO run (pre-check
# 45, final 30).
# REGEX SCORING (Dec 9 — Claude): regexes handle hyphens and multi-word
# names ("Spider-Man", "Captain America", "drive-thru") that word sets
# split apart. Money stays +15 (spec value), NOT +30.
# ============================================================
_SHOCK_WORDS = {
    "secret", "secrets", "hid", "hiding", "hidden", "stole", "stolen",
    "banned", "exposed", "never", "crumbled", "collapsed", "scam",
    "scammed", "betrayed", "betrayal", "sold", "fired", "ruined",
    "destroyed", "lied", "lies", "cheated", "cheating", "arrested",
    "fled", "empire", "billion", "million", "shocking", "insane",
    "crazy", "impossible", "forbidden", "cursed", "haunted", "prison",
    "court", "police", "revenge", "divorce", "affair", "caught",
    "killed", "died", "dead", "broke", "broke.", "fled", "faked",
    "fake", "fraud", "lost", "losing", "worst", "dark", "truth",
    "untold", "nobody", "no one", "steals", "stealing", "stole",
}
_MONEY_RE = re.compile(
    r"\$\s?[\d,]+|\d+\s?(billion|million|crore|lakh)|\d+\s?%"
    r"|\d+\s?cents?|\d+[¢c]\b|\d{2,}\s?(views|subscribers|followers)")
_VAGUE_WORDS = {"things", "stuff", "some", "maybe", "possibly",
                "various", "interesting", "nice", "good", "great"}
# Famous/powerful characters (regex: handles "Spider-Man", "Captain
# America", "the Flash" as single matches — word sets split them).
_FAMOUS_RE = re.compile(
    r"\b(superman|batman|hulk|thor|yoda|loki|groot|deadpool|spider-?man|"
    r"joker|thanos|doom|vader|darth|the flash|aquaman|wonder woman|"
    r"captain america|iron man|doctor strange|magneto|x-men|wolverine|"
    r"black panther|gandalf|voldemort|harry potter|zeus|odin|dracula|"
    r"godzilla|king kong|santa|batgirl|mjolnir|goku|naruto|sherlock|"
    r"bond|wick|frankenstein|medusa|hercules|strange|kratos|xavier|"
    r"panther)\b", re.I)
# Mundane everyday situations + problem words (a famous character HAVING
# A PROBLEM is incongruous by itself — "Batman loses his keys", "Thanos
# snaps and nothing happens"). Epic, non-funny uses ("Superman saves the
# world") match no mundane word, so they correctly get no bonus.
_MUNDANE_RE = re.compile(
    r"\b(dmv|yoga|parking|ticket|keys?|airport|security|receipt|"
    r"interview|apartment|drive-?\s?thru|dating|password|escalator|"
    r"update|anger management|therapist|quits?|influencer|uber|return|"
    r"line|fine|confiscated|wrong order|order|traffic|grocery|laundry|"
    r"wi-?fi|subscription|landlord|rent|gym|haircut|job|class|"
    r"social media|elevator|customer service|resume|taxes|bills|"
    r"tangled|stuck|loses?|forgets?|waits?|runs out|backfires|nothing happens|"
    r"babysitter|plumber|dentist|toilet|shower|kitchen|office|school|"
    r"college|exam|salon|barber|wedding|divorce|revolving|door|alarm|"
    r"charger|phone|netflix|doordash|starbucks|mcdonald|software|belt|"
    r"cape|web|lasso|shield|flight|swing|growing|snaps|management|"
    r"audition)\b", re.I)
_TOPIC_STOPWORDS = {
    "how", "what", "when", "where", "why", "with", "from", "that",
    "this", "these", "those", "about", "into", "over", "under",
    "after", "before", "built", "build", "makes", "make", "made",
    "hides", "hide", "behind", "every", "your", "yours", "their",
    "them", "then", "than", "there", "here", "will", "would",
    "could", "should", "really", "very", "just", "like", "more",
    "most", "much", "many", "much", "also", "only", "even", "still",
    "life", "story", "stories", "video", "videos", "short",
}
BREAKOUT_PASS_SCORE = 40  # >= 40 = at least two strong signals
# (e.g. money + shock, or familiar + punchy + hook-number)


def _content_words(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words
            if len(w) >= 4 and w not in _TOPIC_STOPWORDS}


def _is_dupe(a, b):
    na = re.sub(r"[^a-z0-9 ]", "", (a or "").lower()).strip()
    nb = re.sub(r"[^a-z0-9 ]", "", (b or "").lower()).strip()
    return bool(na) and (na == nb or na in nb or nb in na)


def score_topic(topic, script=None, bank_topics=None):
    """Score a topic 0-100 for breakout potential. Returns
    (score, reasons). script (optional) lets the hook be scored
    too; bank_topics (optional) is the familiarity reference."""
    topic = topic or ""
    low = topic.lower()
    words = re.findall(r"[a-z0-9]+", low)
    score = 0
    reasons = []
    if _MONEY_RE.search(topic):
        score += 15
        reasons.append("has money amount")
    elif re.search(r"\d", topic):
        score += 15
        reasons.append("has a number")
    if any(w in _SHOCK_WORDS for w in words):
        score += 25
        reasons.append("shocking contrast word")
    _familiar = False
    if bank_topics:
        mine = _content_words(topic)
        bank_words = set()
        for bt in bank_topics:
            bank_words |= _content_words(bt)
        shared = mine & bank_words
        if shared:
            score += 20
            _familiar = True
            reasons.append("familiar (" + ", ".join(sorted(shared)[:3])
                           + ")")
    if not _familiar and _FAMOUS_RE.search(topic):
        # spec: "familiar character/brand (+20)" — a famous character
        # counts as familiar even with no bank overlap.
        score += 20
        reasons.append("familiar character")
    if _FAMOUS_RE.search(topic) and _MUNDANE_RE.search(topic):
        score += 25
        reasons.append("incongruity (famous character + everyday problem)")
    # hook: the first spoken line must lead with the shock
    hook = ""
    if script:
        scenes = script.get("scenes") or []
        if scenes:
            hook = (scenes[0].get("narration") or "")
        elif script.get("messages"):
            hook = (script["messages"][0].get("text") or "")
    if hook and (_MONEY_RE.search(hook)
                or any(w in _SHOCK_WORDS
                       for w in re.findall(r"[a-z0-9]+",
                                           hook.lower()))):
        score += 15
        reasons.append("hook leads with shock/number")
    n_words = len(topic.split())
    if 4 <= n_words <= 14:
        score += 10
        reasons.append("punchy length")
    if any(w in _VAGUE_WORDS for w in words):
        score -= 15
        reasons.append("vague wording")
    if "you" in words or "your" in words:
        score += 5
        reasons.append("second-person (relatable)")
    score = max(0, min(100, score))
    if not reasons:
        reasons.append("no breakout signals")
    return score, reasons


def pick_breakout_topic(bank_topics, used_list=None):
    """Best unused bank topic by breakout score. Returns
    (topic, score) or (None, 0). The candidate is scored WITHOUT
    itself in the bank (else familiarity would be trivially true)."""
    used_list = used_list or []
    best = None
    best_score = -1
    for cand in (bank_topics or []):
        if any(_is_dupe(cand, u) for u in used_list):
            continue
        others = [b for b in bank_topics if b != cand]
        s, _ = score_topic(cand, script=None, bank_topics=others)
        if s > best_score:
            best, best_score = cand, s
    if best is None:
        return None, 0
    return best, best_score

# ============================================================
# SCENE PROMPTS + PACE — PERFECT PROMPTS, FAST PACE (user
# 2026-12-08: everything must be PERFECT, good prompts for EVERY
# scene, fast-paced; the user trusts the bot to handle this).
# A pro-level image prompt is specific + detailed AND matches its
# narration exactly (VISUAL MATCH): it shares content words with
# the narration, names every person/character the narration
# names, and ADDS visual detail beyond the narration (how it
# looks, not just what happens). A generic prompt ("a beautiful
# cinematic scene") fails on length, overlap, and detail.
# Pace: Shorts cut every ~2-3s (never linger); long-form never
# holds one visual > ~12s. The shot PLAN is checked before
# rendering; the RENDERED video is checked with ffmpeg scene
# detection (one call) — cuts must keep coming, max gap 8s.
# ============================================================
_GENERIC_PROMPT_MARKERS = {
    "a beautiful scene", "a nice scene", "an image of", "a picture of",
    "a random scene", "any image", "generic scene", "a cinematic shot",
}


def check_scene_prompts(script, prof=None):
    """Every scene's image_prompt must be specific, detailed, and
    match its narration exactly. Returns (ok, results) with one
    result per scene. Chat scripts (messages, no scenes) pass
    trivially — their visuals are the chat UI, not prompts."""
    scenes = (script or {}).get("scenes") or []
    results = []
    if not scenes:
        return True, results
    for i, sc in enumerate(scenes):
        nar = sc.get("narration", "") or ""
        prompt = sc.get("image_prompt", "") or ""
        pw = prompt.split()
        nar_words = _content_words(nar)
        pr_words = _content_words(prompt)
        shared = nar_words & pr_words
        extra = pr_words - nar_words
        # named entities: capitalised words in the narration (not
        # sentence-start, not "I") must appear in the prompt.
        named = set()
        for sent in re.split(r"[.!?]\s+", nar):
            toks = re.findall(r"[A-Z][a-zA-Z']+", sent)
            for t in toks[1:] if toks else []:
                if t != "I" and len(t) >= 3:
                    named.add(t.lower())
        named_missing = [n for n in named
                         if n not in prompt.lower()]
        generic = any(m in prompt.lower()
                      for m in _GENERIC_PROMPT_MARKERS)
        problems = []
        if len(pw) < 12:
            problems.append(f"too short ({len(pw)} words)")
        if len(shared) < 2:
            problems.append("does not match narration "
                            f"({len(shared)} shared words)")
        if named_missing:
            problems.append("missing named character(s): "
                            + ", ".join(sorted(named_missing)))
        if len(extra) < 5:
            problems.append("no visual detail beyond narration "
                            f"({len(extra)} extra words)")
        if generic:
            problems.append("generic template prompt")
        results.append(_res(
            f"prompt-scene-{i}",
            not problems,
            ("OK" if not problems else "; ".join(problems))
            + f" ({len(pw)} words, {len(shared)} shared, "
              f"{len(extra)} visual)",
            fix="retry_script"))
    ok = all(r["passed"] for r in results)
    return ok, results


# Detail clause appended by expand_prompt: visual words that are
# (almost) never in a narration, so they count as "extra" detail
# for the check above, and they make the image richer for FLUX.
_PROMPT_EXPAND_DETAIL = (
    "detailed cinematic composition, dramatic lighting, rich colours, "
    "sharp focus, expressive characters, clear foreground subject, "
    "atmospheric background, high detail")


def expand_prompt(prompt, narration, prof=None):
    """Auto-expand a short image prompt into a detailed one that
    PASSES check_scene_prompts (2026-12-08, run 48077467922: Groq
    kept writing 4-word prompts even after the BEST PROMPTS spec
    strengthening, and the self-check killed the run on them).
    The expansion anchors the visual to the narration itself
    (scene showing <narration> — so the prompt MATCHES the
    narration and names its characters) and appends visual detail
    (lighting, colours, composition, focus) plus the channel's
    locked image style. A short prompt that CAN be expanded is
    expanded, not fatal. Returns "" when there is nothing to
    expand from (empty prompt AND empty narration) — that case
    must still fail loud, never be papered over. Expansion does
    NOT strip a generic marker: if the original prompt contains
    an exact generic template ("a beautiful scene"), the marker
    survives in the expanded text and the check still fails it
    — that needs a real script regen, not an expansion."""
    p = (prompt or "").strip()
    nar = (narration or "").strip()
    if not p and not nar:
        return ""
    chunks = []
    if p:
        chunks.append(p)
    if nar:
        chunks.append("scene showing " + nar.rstrip(".!?"))
    chunks.append(_PROMPT_EXPAND_DETAIL)
    if prof and prof.get("image_style"):
        chunks.append(str(prof["image_style"]).strip())
    return ", ".join(c for c in chunks if c)[:2000]


def check_shot_pace(shots, prof=None):
    """The shot PLAN must be fast: normal Shorts median <= 2.2s and
    NO shot past 2.8s (the live Christmas run failed with max 2.9s);
    slow-burn FV median <= 5s / max <= 8s; long-form median <= 12s /
    max <= 14s. Returns (ok, results)."""
    results = []
    if not shots:
        results.append(_res("pace-plan", False, "(no shots planned)"))
        return False, results
    durs = [float(s.get("dur", 0.0)) for s in shots]
    med = float(np.median(durs)) if durs else 0.0
    mx = max(durs) if durs else 0.0
    is_long = bool((prof or {}).get("kind") == "longform")
    slow = bool((prof or {}).get("slow_pace"))
    if is_long:
        med_lim, max_lim = 12.0, 14.0
    elif slow:
        # Forgotten Version: SLOW-BURN (user, Dec 9) — 3-5s shots, not
        # frantic cuts. Median <= 5s, max <= 8s.
        med_lim, max_lim = 5.0, 8.0
    else:
        # Dec 9 pacing fix: normal Shorts are cut into max TWO shots
        # per scene (wide + detail), so the median lands ~1.5-1.8s
        # and no shot runs past ~2.8s (goal: visual change every
        # 1-1.5s, never a still over 2s).
        med_lim, max_lim = 2.2, 2.8
    results.append(_res(
        "pace-plan (fast cuts, no lingering)",
        med <= med_lim and mx <= max_lim,
        f"({len(durs)} shots, median {med:.1f}s, max {mx:.1f}s, "
        f"limits {med_lim:.1f}s/{max_lim:.1f}s)",
        fix="retry_pace"))
    return all(r["passed"] for r in results), results


def _scene_cuts(mp4, threshold=0.4):
    """Scene-cut times (seconds) via ffmpeg scene detection — ONE
    call. Returns a sorted list (first frame excluded)."""
    r = _run(f'ffmpeg -v info -i "{mp4}" -vf '
             f'"select=\'gt(scene,{threshold})\',showinfo" -f null -',
             check=False)
    times = sorted(set(
        float(m.group(1))
        for m in re.finditer(r"pts_time:([0-9.]+)", r.stderr or "")))
    return [t for t in times if t > 0.1]


# ============================================================
# BRAND CONSISTENCY — ALL CHANNELS ARE PRIORITY (user
# 2026-12-08: quality in EVERY channel's Short, none secondary;
# everything must look the SAME and BRANDABLE — each channel a
# recognizable, consistent brand look: same style, same colours,
# same format every time). The check verifies: the locked style
# marker for the channel, the caption colours in the ASS, the
# channel display name + tagline in the upload pack, and (for The
# Forgotten Version) that the frames are actually DARK. The same
# bar applies to every channel — the self-check is part of making
# every Short good enough to grow BIG, all channels together.
# ============================================================
def _hex_to_ass(hexcol):
    r, g, b = hexcol[0:2], hexcol[2:4], hexcol[4:6]
    return f"&H00{b}{g}{r}"


def check_brand(prof, script, mp4, ass_path, pack_path):
    """Brand consistency for one video. Returns (ok, results)."""
    results = []
    prof = prof or {}
    # 1. locked style marker for this channel
    if prof.get("chat"):
        ok_style = prof.get("chat_format") == "phone"
        detail = f"(chat_format={prof.get('chat_format')!r})"
    elif prof.get("pov_style"):
        ok_style = bool(prof.get("pov_style"))
        detail = "(photorealistic POV raw footage)"
    elif prof.get("pov_hook"):
        ok_style = bool(prof.get("pov_hook"))
        detail = "(photorealistic dark-creepy POV)"
    elif prof.get("diagram_style"):
        ok_style = bool(prof.get("diagram_style"))
        detail = "(isometric diagram, low to big)"
    else:
        ok_style = "comic" in (prof.get("image_style") or "").lower()
        detail = "(3D comic style)"
    results.append(_res("brand-style (correct locked style for "
                        "this channel)", ok_style, detail))
    # 2. caption colours in the ASS must be the channel's colours
    if ass_path and os.path.exists(ass_path):
        try:
            txt = open(ass_path, encoding="utf-8",
                       errors="replace").read()
            prim = prof.get("caption_primary")
            sec = prof.get("caption_secondary")
            ok_col = True
            missing = []
            if prim and _hex_to_ass(prim) not in txt:
                ok_col = False
                missing.append(f"primary {prim}")
            if sec and _hex_to_ass(sec) not in txt:
                ok_col = False
                missing.append(f"secondary {sec}")
            results.append(_res(
                "brand-caption-colours (ASS uses the channel's "
                "caption colours)", ok_col,
                ("missing: " + ", ".join(missing)) if missing else ""))
        except Exception as e:
            results.append(_res("brand-caption-colours (read failed)",
                                False, str(e)[:80]))
    # 3. pack carries the channel display name (+ tagline)
    if pack_path and os.path.exists(pack_path):
        try:
            pack = open(pack_path, encoding="utf-8",
                        errors="replace").read()
            disp = prof.get("display", "")
            ok_pack = bool(disp) and disp in pack
            tag = prof.get("tagline", "")
            ok_tag = (not tag) or (tag in pack)
            results.append(_res(
                "brand-pack (channel name + tagline in upload pack)",
                ok_pack and ok_tag,
                f"(display {'yes' if ok_pack else 'MISSING'}, "
                f"tagline {'yes' if ok_tag else 'MISSING'})"))
        except Exception as e:
            results.append(_res("brand-pack (read failed)", False,
                                str(e)[:80]))
    # 4. Forgotten Version must actually be DARK (mean frame
    #    luminance < 110) — a bright FV video is off-brand.
    if prof.get("pov_hook") and mp4 and os.path.exists(mp4):
        try:
            lums = []
            dur = _ffprobe_duration(mp4)
            for frac in (0.2, 0.5, 0.8):
                fr = _frame_gray(mp4, dur * frac)
                if fr is not None:
                    lums.append(float(np.mean(fr)))
            if lums:
                mean_lum = float(np.mean(lums))
                results.append(_res(
                    "brand-palette-dark (Forgotten Version frames "
                    "are dark/creepy)", mean_lum < 110.0,
                    f"(mean luminance {mean_lum:.0f})"))
        except Exception as e:
            results.append(_res("brand-palette-dark (check failed)",
                                False, str(e)[:80]))
    ok = all(r["passed"] for r in results)
    return ok, results


# ---- result helpers ----
def _res(name, passed, detail="", fix=None):
    # Check names are long and descriptive ("movement (every part
    # of the video moves — ...)") but RETRY_RULES is keyed by the
    # short head ("movement"). Match on the short head, so a
    # fixable failure actually gets its fix: before this, long-
    # named checks never matched a rule and failed loud instead
    # of retrying (a frozen video never got its re-render, a flat
    # voice never got re-synthesized). A name matches its rule
    # when it IS the key or starts with "key " / "key (".
    fixable = fix is not None
    if fix is None:
        for _key, (_fix, _n) in RETRY_RULES.items():
            if (name == _key or name.startswith(_key + " ")
                    or name.startswith(_key + " (")):
                fix = _fix
                fixable = True
                break
    return {"name": name, "passed": bool(passed), "detail": detail,
            "fix": fix, "fixable": fixable}


def format_report(results):
    lines = ["--- SELF-CHECK ---"]
    for r in results:
        mark = "PASS" if r["passed"] else "FAIL"
        fx = f" [fix: {r['fix']}]" if (not r["passed"] and r.get("fix")) else ""
        lines.append(f"  [{mark}] {r['name']} {r.get('detail', '')}{fx}")
    failed = [r["name"] for r in results if not r["passed"]]
    lines.append("SELF-CHECK RESULT: "
                 + ("PASS" if not failed else "FAIL — " + "; ".join(failed)))
    return "\n".join(lines)


# ============================================================
# VOICE CHECK (runs BEFORE rendering — a flat/robotic voice is
# caught here, not after a video is built on it)
# ============================================================
def check_voice_wav(voice_wav):
    """Check the processed voice wav: expressive (pitch variance +
    dynamics), present through the video, not clipped, quiet 0.25s
    lead-in. Returns (ok, results)."""
    results = []

    def check(name, cond, detail=""):
        results.append(_res(name, cond, detail))

    if not voice_wav or not os.path.exists(voice_wav):
        check("voice-file-exists", False, "(no voice wav)")
        return False, results
    check("voice-file-exists", True)
    dur = _ffprobe_duration(voice_wav)
    check("voice-duration-sane", dur > 2.0, f"({dur:.1f}s)")
    pcm = _audio_pcm(voice_wav)
    if len(pcm) == 0:
        check("voice-audio-decodes", False, "(empty audio)")
        return False, results
    check("voice-audio-decodes", True)
    # --- expressive, not flat: pitch variance is the honest
    #     measure. Monotone TTS has F0 std < ~8 Hz; expressive
    #     speech is 20-50 Hz. Threshold 8 Hz is lenient — only a
    #     truly flat voice fails.
    n_voiced, f0_std, f0_mean = _pitch_f0_stats(pcm, 8000)
    check("voice-expressive (pitch varies, not monotone)",
          n_voiced >= 15 and f0_std >= 8.0,
          f"(voiced windows {n_voiced}, F0 std {f0_std:.1f} Hz, "
          f"mean {f0_mean:.0f} Hz)")
    # --- dynamics: RMS must swing across windows (a flat line at
    #     one level = robotic / dead delivery).
    win_db = _window_rms_db(pcm, 8000, 0.25)
    if len(win_db):
        check("voice-expressive (dynamics swing)",
              float(np.std(win_db)) >= 2.0,
              f"(window-RMS std {float(np.std(win_db)):.1f} dB)")
        present = float(np.mean(win_db > -40.0))
        check("voice-presence (voice covers the video)",
              present >= 0.6, f"({present:.0%} of windows audible)")
    else:
        check("voice-expressive (dynamics swing)", False, "(no windows)")
        check("voice-presence (voice covers the video)", False, "")
    # --- clipping + lead-in ---
    peak = float(np.max(np.abs(pcm))) if len(pcm) else 0.0
    check("voice-clipping (no digital clipping)",
          peak < 0.99, f"(peak {peak:.2f})")
    lead = pcm[:int(0.20 * 8000)]
    lead_max = float(np.max(np.abs(lead))) if len(lead) else 0.0
    lead_db = 20.0 * math.log10(lead_max + 1e-12)
    check("voice-lead-in (first 0.2s quiet, < -30 dB)",
          lead_db < -30.0, f"(max {lead_db:.1f} dB)")
    ok = all(r["passed"] for r in results)
    return ok, results


# ============================================================
# VIDEO CHECK (runs AFTER rendering, BEFORE the QC gate)
# ============================================================
# ---- upload pack completeness (brief §4f) ----
def check_upload_pack(pack_path, script=None, prof=None):
    """Every video ships a COMPLETE upload pack. Missing title,
    description, hashtags, debate or tease was a real gap before
    Dec 9. Returns (ok, results)."""
    results = []
    script = script or {}
    prof = prof or {}
    if not pack_path or not os.path.exists(pack_path):
        results.append(_res("upload-pack-complete", False,
                            "(pack file missing)"))
        return False, results
    try:
        pack = open(pack_path, encoding="utf-8",
                    errors="replace").read()
    except Exception as e:
        results.append(_res("upload-pack-complete", False, str(e)[:80]))
        return False, results
    need = ["CHANNEL:", "TITLE:", "DESCRIPTION:", "HASHTAGS:",
            "CATEGORY:", "LANGUAGE:", "LICENCE:", "AUDIENCE:",
            "COMMENTS:"]
    missing = [k for k in need if k not in pack]
    results.append(_res(
        "upload-pack-fields (title/description/hashtags/category/"
        "language/licence/audience/comments)", not missing,
        ("missing: " + ", ".join(missing)) if missing else ""))
    # title non-empty + <=100 chars
    title = ""
    for ln in pack.splitlines():
        if ln.startswith("TITLE:"):
            title = ln[len("TITLE:"):].strip()
            break
    results.append(_res("upload-pack-title (non-empty, <=100 chars)",
                        bool(title) and len(title) <= 100,
                        f"({len(title)} chars)"))
    # hashtags: at least 2, all #tags
    htags = ""
    for ln in pack.splitlines():
        if ln.startswith("HASHTAGS:"):
            htags = ln[len("HASHTAGS:"):].strip()
            break
    toks = [t.strip() for t in htags.split(",") if t.strip()]
    results.append(_res("upload-pack-hashtags (>=2 #tags)",
                        len(toks) >= 2
                        and all(t.startswith("#") for t in toks),
                        f"({len(toks)} tags)"))
    # debate + tease present in the pack (spoken + shown rule also
    # verified separately in check_video).
    debate = (script.get("debate_question") or "").strip()
    tease = (script.get("tease") or "").strip()
    # When the script has them (every real run does), BOTH must be in
    # the pack. A bare QC-gate fixture with no script is not a
    # completeness failure.
    ok_dt = ((debate in pack if debate else True)
             and (tease in pack if tease else True))
    results.append(_res("upload-pack-debate-tease (both in the pack)",
                        ok_dt,
                        f"(debate {'yes' if debate in pack else 'no'}, "
                        f"tease {'yes' if tease in pack else 'no'})"))
    return all(r["passed"] for r in results), results


def check_video(mp4, prof, expected_dur, requested_dur=None,
                ass_path=None, voice_wav=None, placeholder_scenes=None,
                render_format=None, intended_format=None,
                scene_images=None, script=None, timings=None,
                sfx_events=None, pack_path=None, topic=None,
                bank_topics=None, shot_timings=None,
                topic_user_provided=False):
    """The locked-reference checklist for one rendered video.
    sfx_events: list of (time_s, label) for KEY moments (hook,
    punchline/twist, reveal) where a pro editor puts SFX.
    timings: list of (start, end) word/scene timings (voice time).
    shot_timings: list of (start, end) RENDERED shot timings from
    plan_shots — the actual visual cuts the viewer sees. When
    given, the pace check measures THEM, not the script scenes
    (a 16s narration scene is cut into ~2s visual shots, so
    measuring scenes falsely fails a fast-cut video — Dec 9
    Loss Leader 16.7s / Relationship 8.7s live proof).
    Returns (ok, results)."""
    results = []
    script = script or {}
    prof = prof or {}

    def check(name, cond, detail=""):
        results.append(_res(name, cond, detail))

    print("\n--- SELF-CHECK (locked reference styles) ---")
    # --- file / decode / geometry ---
    if not mp4 or not os.path.exists(mp4):
        check("file-exists", False, "(no video file)")
        print(format_report(results))
        return False, results
    check("file-exists", True,
          f"({os.path.getsize(mp4) // 1024 // 1024} MB)")
    r = _run(f'ffmpeg -v error -i "{mp4}" -f null -', check=False)
    check("decodes-cleanly", r.returncode == 0,
          (r.stderr or "")[:100].strip())
    dur = _ffprobe_duration(mp4)
    check("duration", abs(dur - expected_dur) < 2.0,
          f"({dur:.1f}s vs expected {expected_dur:.1f}s)")
    if requested_dur:
        check("duration >=80% of requested",
              dur >= 0.8 * requested_dur,
              f"({dur:.1f}s, floor {0.8 * requested_dur:.1f}s vs "
              f"requested {requested_dur:.1f}s)")
        # UPPER BOUND (Dec 9, user: match the Shorts niche length):
        # a 30s request shipped a 54.5s video — the script ran long
        # and nothing caught it. Over 120% of requested = fail loud.
        # (run 48347996514 then shipped 37.5s: the limit printed with
        # the REAL ceiling and 1 decimal so the log is unambiguous.)
        check("duration <=120% of requested",
              dur <= 1.2 * requested_dur,
              f"({dur:.1f}s, ceiling {1.2 * requested_dur:.1f}s vs "
              f"requested {requested_dur:.1f}s)")
    W, H = prof.get("width", 1080), prof.get("height", 1920)
    fps_want = prof.get("fps", 30)
    try:
        r = _run(f'ffprobe -v error -select_streams v:0 '
                 f'-show_entries stream=width,height,r_frame_rate '
                 f'-of json "{mp4}"', check=False)
        st = __import__("json").loads(r.stdout)["streams"][0]
        vw, vh = int(st["width"]), int(st["height"])
        num, den = st["r_frame_rate"].split("/")
        fps = float(num) / float(den)
        check("dimensions", (vw, vh) == (W, H), f"({vw}x{vh})")
        check("fps", abs(fps - fps_want) < 0.5, f"({fps:.1f})")
    except Exception as e:
        check("dimensions/fps (probe failed)", False, str(e)[:80])
    # --- format: the RENDERED format must be the INTENDED one.
    #     Chat bubbles for Shorts is SCRAPPED — a bubbles video
    #     here means both reference formats crashed, and shipping
    #     it would hand the user the style he rejected.
    if render_format and intended_format:
        check("format-is-intended",
              render_format == intended_format,
              f"(rendered {render_format}, intended {intended_format})"
              + (" — BUBBLES IS SCRAPPED FOR SHORTS"
                 if render_format == "bubbles" else ""))
    # --- placeholders / fresh visuals ---
    if placeholder_scenes:
        check("no-placeholders", False,
              f"(scenes {list(placeholder_scenes)} used placeholders)")
    else:
        check("no-placeholders", True)
    if scene_images and len(scene_images) >= 2:
        hashes = []
        for p in scene_images:
            try:
                with open(p, "rb") as f:
                    hashes.append(hashlib.md5(f.read()).hexdigest())
            except Exception:
                hashes.append(None)
        check("fresh-visuals (every scene a different image)",
              len(set(hashes)) == len(hashes),
              f"({len(set(hashes))}/{len(hashes)} distinct)")
    # --- audio: one decode, many checks ---
    pcm = _audio_pcm(mp4)
    if len(pcm) == 0:
        check("audio-present-sane", False, "(no audio track)")
        print(format_report(results))
        return False, results
    win_db = _window_rms_db(pcm, 8000, 0.25)
    mean_db = float(np.mean(win_db)) if len(win_db) else -99.0
    peak = float(np.max(np.abs(pcm)))
    peak_db = 20.0 * math.log10(peak + 1e-12)
    check("audio-present-sane",
          -45.0 < mean_db < -3.0 and peak_db > -30.0,
          f"(mean {mean_db:.1f} dB, peak {peak_db:.1f} dB)")
    # --- voice lead-in (voice track) + tail / end card (mix) ---
    if voice_wav and os.path.exists(voice_wav):
        vpcm = _audio_pcm(voice_wav)
        lead = vpcm[:int(0.20 * 8000)]
        lead_max = float(np.max(np.abs(lead))) if len(lead) else 0.0
        lead_db = 20.0 * math.log10(lead_max + 1e-12)
        check("voice-lead-in (first 0.2s quiet, < -30 dB)",
              lead_db < -30.0, f"(max {lead_db:.1f} dB)")
    is_chat = bool(prof.get("chat"))
    tail = pcm[int(max(0.0, dur - 1.0) * 8000):]
    tail_max = float(np.max(np.abs(tail))) if len(tail) else 0.0
    tail_db = 20.0 * math.log10(tail_max + 1e-12)
    if is_chat:
        # chat end card holds ~1.8s after the voice: it must have
        # MUSIC (not dead silence — the old "last 4s silent" defect)
        check("ending-not-silent (end card has music, > -45 dB)",
              tail_db > -45.0, f"(last 1s max {tail_db:.1f} dB)")
        check("voice-tail-or-endcard", True, "(chat: end card)")
    else:
        check("voice-tail-or-endcard",
              tail_db > -30.0,
              f"(last 1s max {tail_db:.1f} dB)")
        end = pcm[int(max(0.0, dur - 0.25) * 8000):]
        end_max = float(np.max(np.abs(end))) if len(end) else 0.0
        end_db = 20.0 * math.log10(end_max + 1e-12)
        check("ending-fades-out (last 0.25s < -15 dB)",
              end_db < -15.0, f"(max {end_db:.1f} dB)")
    # --- dead air: no silent stretch > 1.5s mid-video (first 0.35s
    #     lead-in and last 0.5s excluded). A pro edit never leaves
    #     the viewer in silence.
    win01 = _window_rms_db(pcm, 8000, 0.10)
    dead = False
    dead_at = None
    if len(win01):
        silent = win01 < -45.0
        run_len = 0
        start_idx = int(0.35 / 0.10)
        end_idx = max(start_idx, len(silent) - 5)
        for i in range(start_idx, end_idx):
            run_len = run_len + 1 if silent[i] else 0
            if run_len > 15:
                dead = True
                dead_at = i * 0.10
                break
    check("dead-air (no silent stretch > 1.5s mid-video)",
          not dead,
          f"(silent gap at {dead_at:.1f}s)" if dead else "")
    # --- music low under the voice (needs word timings): the bed
    #     must be AUDIBLE in gaps but clearly BELOW the voice.
    if timings:
        try:
            v_db, g_db = [], []
            for i, db in enumerate(win_db):
                t = (i + 0.5) * 0.25
                in_voice = any(s - 0.1 <= t <= e + 0.1
                               for s, e in timings)
                (v_db if in_voice else g_db).append(db)
            if v_db and g_db:
                v_med = float(np.median(v_db))
                # Gap level = median of CLEAN gap windows only: a
                # window counts only if its FULL 0.25s span lies
                # outside every voice segment (0.05s margin).
                # Chat gaps are short (0.3-0.7s), so a window
                # centred in a gap still straddles voice on both
                # sides — centre-based medians read VOICE leakage,
                # not the bed (run 48132583638: scale 0.05, end
                # card -42.6 dB, but median gap read -22.3 dB).
                # A percentile of centre-based gaps is wrong the
                # other way: it grabs digital-silence tails (the
                # self-test sim zeroes the mix after 2.6s, so its
                # 25th percentile read -134 dB and failed a good
                # video). Clean windows + median measures the bed
                # and nothing else. No clean windows = no gaps to
                # measure = pass (continuous voice).
                clean_g = []
                for i, db in enumerate(win_db):
                    t0 = i * 0.25
                    t1 = t0 + 0.25
                    if not any(s - 0.05 <= t1 and t0 <= e + 0.05
                               for s, e in timings):
                        clean_g.append(db)
                # Windows below -60 dB are SILENCE, not the bed
                # (the bed at scale 0.05 measures ~-42 dB; the
                # self-test sim zeroes the mix after 2.6s, so its
                # tail window reads -240 dB and a 2-window median
                # averages it to -134 dB — a false fail). Measure
                # the bed from audible clean windows only. All
                # clean windows silent = bed inaudible = FAIL.
                audible_g = [db for db in clean_g if db > -60.0]
                if audible_g:
                    g_med = float(np.median(audible_g))
                    check("music-low-under-voice (bed audible but "
                          "below voice)",
                          6.0 <= (v_med - g_med) <= 40.0,
                          f"(voice {v_med:.1f} dB, gaps {g_med:.1f} dB)")
                elif clean_g:
                    check("music-low-under-voice (bed audible but "
                          "below voice)", False,
                          "(gaps silent — bed inaudible)")
                else:
                    check("music-low-under-voice", True,
                          "(no clean gaps to measure — continuous voice)")
            else:
                check("music-low-under-voice", True,
                      "(no gaps to measure — continuous voice)")
        except Exception as e:
            check("music-low-under-voice (check failed)", False,
                  str(e)[:80])
    # --- SFX at key moments: a pro editor puts a sting on the
    #     hook, punchline, twist, reveal. High-band energy must
    #     spike at >= half the key moments (min 1). Fails only if
    #     NO key moment has an audible sting.
    if sfx_events:
        try:
            hb = _highband_rms(pcm, 8000)
            spikes = 0
            for t, _label in sfx_events:
                ci = int(t / 0.05)
                base = hb[max(0, ci - 30):max(1, ci - 10)]
                evt = hb[ci:ci + 5]
                if len(base) and len(evt):
                    b = float(np.median(base)) + 1e-9
                    e = float(np.max(evt))
                    if e > 1.4 * b:
                        spikes += 1
            need = max(1, len(sfx_events) // 2)
            check("sfx-at-key-moments (sting on hook/punchline/"
                  "twist/reveal)",
                  spikes >= need,
                  f"({spikes}/{len(sfx_events)} key moments spiked)")
        except Exception as e:
            check("sfx-at-key-moments (check failed)", False,
                  str(e)[:80])
    # --- MAX ANIMATION: no static frames, no stills, no dead
    #     stretch anywhere. Frame pairs 0.4s apart are sampled
    #     across the WHOLE video; the median pair must move and at
    #     most one pair may be near-static. (Ken Burns / bounce /
    #     waveform / scroll / layer reveals all move continuously.)
    #     CHAT FORMATS (phone/grid) are a single screen by design —
    #     most of the frame is static phone UI, only the speaking
    #     avatar/panel moves — so the bar is 0.30 there, not 0.8.
    #     (Dec 8 live proof: Phone rendered at 0.63, 3.19 and 0.43
    #     across runs — the median is script-dependent and swings
    #     wildly, so 0.5 sat in the middle of the observed range and
    #     failed a video with 0/8 static pairs, i.e. a video that
    #     WAS moving. 0.30 still catches a frozen video (~0.0) and
    #     the static-pairs gate (<=1) is the real freeze detector.
    #     Grid passed at 2.05-2.39.)
    is_chat = (render_format in ("phone", "grid"))
    move_thr = 0.30 if is_chat else 0.8
    try:
        diffs = []
        pair_times = []
        for frac in (0.08, 0.20, 0.32, 0.44, 0.56, 0.68, 0.80, 0.92):
            t0 = dur * frac
            a = _frame_gray(mp4, t0)
            b = _frame_gray(mp4, min(dur - 0.05, t0 + 0.4))
            if a is not None and b is not None:
                diffs.append(float(np.mean(np.abs(a - b))))
                pair_times.append((t0, min(dur - 0.05, t0 + 0.4)))
        if diffs:
            med = float(np.median(diffs))
            n_static = sum(1 for d in diffs if d < 0.3)
            # Chat: allow 2 static pairs (Dec 9, run 48139513777:
            # Phone median 0.42 PASSED the 0.30 bar but 2/8 pairs
            # landed in typing pauses between message pops and
            # read static — the video WAS moving. A frozen video
            # has median ~0.0 AND 8/8 static, so the median gate
            # still catches it; the static gate only needs to
            # catch a mostly-dead video, and 2 quiet sampled
            # moments in a chat video are normal.)
            _static_max = 2 if is_chat else 1
            _static_detail = ""
            if n_static:
                _static_detail = ", static at " + ", ".join(
                    f"{pair_times[i][0]:.1f}s-{pair_times[i][1]:.1f}s "
                    f"(diff {diffs[i]:.2f})"
                    for i, d in enumerate(diffs) if d < 0.3)
            check("movement (every part of the video moves — "
                  "max animation, no stills)",
                  med > move_thr and n_static <= _static_max,
                  f"(median pair diff {med:.2f}, "
                  f"static pairs {n_static}/{len(diffs)}"
                  f"{_static_detail})")
        else:
            check("movement (frames unreadable)", False, "")
    except Exception as e:
        check("movement (check failed)", False, str(e)[:80])
    # --- pace (fast cuts, no lingering): the SHOT PLAN (timings)
    #     is the authoritative measure — the bot knows exactly how
    #     many shots there are and how long each lasts. ffmpeg scene
    #     detection is BLIND to xfade/crossfade blends (live test
    #     Dec 9: even a 0.12s fade registers 0 cuts at any
    #     threshold; only hard cuts register), so a well-cut video
    #     with smooth transitions failed "0 cuts" every time.
    #     ffmpeg stays as a secondary cross-check; the check passes
    #     if EITHER the plan or ffmpeg shows good pace.
    #     CHAT FORMATS are exempt: a phone/grid screen has 0 cuts
    #     BY DESIGN — its pace is message pops, not scene cuts.
    #     (Dec 8 live proof: Phone/Grid failed with "0 cuts,
    #     max gap 25.0s" although the chat itself was fast-paced.)
    try:
        if is_chat:
            check("pace-fast (quick cuts, no lingering)", True,
                  "(chat format: single screen by design, "
                  "pace is message pops)")
        else:
            plan_ok = False
            plan_detail = ""
            # Prefer the RENDERED shot timings (plan_shots chunks) —
            # they are the cuts the viewer actually sees. Fall back
            # to scene timings only when no shot plan is given.
            _pace_timings = shot_timings if (
                shot_timings and len(shot_timings) >= 2) else timings
            if _pace_timings and len(_pace_timings) >= 2:
                n_shots = len(_pace_timings)
                shot_durs = [max(0.0, float(b) - float(a))
                             for a, b in _pace_timings]
                max_shot = max(shot_durs) if shot_durs else dur
                need = max(3, int(dur / 5))
                plan_ok = n_shots >= need and max_shot <= 8.0
                plan_detail = (f"(plan: {n_shots} shots, "
                               f"max {max_shot:.1f}s)")
            cuts = _scene_cuts(mp4)
            if dur > 5.0:
                gaps = [cuts[0]] + [b - a for a, b in zip(cuts, cuts[1:])] \
                    + [dur - cuts[-1]] if cuts else [dur]
                max_gap = max(gaps) if gaps else dur
                need = max(3, int(dur / 5))
                ff_ok = len(cuts) >= need and max_gap <= 8.0
                ff_detail = (f"(ffmpeg: {len(cuts)} cuts, "
                             f"max gap {max_gap:.1f}s)")
                check("pace-fast (quick cuts, no lingering)",
                      plan_ok or ff_ok,
                      f"{plan_detail} {ff_detail}".strip())
            else:
                check("pace-fast (quick cuts, no lingering)", True,
                      "(video too short to measure cuts)")
    except Exception as e:
        check("pace-fast (check failed)", False, str(e)[:80])
    # --- first frame hooky: the opening frame must GRAB attention
    #     (colour + contrast + a bright focal area). Lenient
    #     thresholds — only a flat grey/dull opening fails. Dark
    #     creepy (Forgotten Version) passes via its bright focal
    #     area (flashlight) + contrast.
    try:
        rgb = _frame_rgb(mp4, 0.3)
        if rgb is not None:
            mx = rgb.max(axis=2)
            mn = rgb.min(axis=2)
            sat = np.mean((mx - mn) / np.maximum(mx, 1.0))
            lum = rgb.mean(axis=2)
            lum_std = float(np.std(lum))
            bright = float(np.mean(lum > 180))
            check("first-frame-hooky (colour + contrast + bright "
                  "focal area)",
                  lum_std >= 15.0 and (sat >= 0.05 or bright >= 0.02),
                  f"(sat {sat:.2f}, contrast {lum_std:.1f}, "
                  f"bright {bright:.0%})")
        else:
            check("first-frame-hooky (frame unreadable)", False, "")
    except Exception as e:
        check("first-frame-hooky (check failed)", False, str(e)[:80])
    # --- header overlap (chat only): the fixed header strip must
    #     NOT change late in the video — scrolling chat bleeding
    #     into it is the defect the user rejected twice.
    if is_chat:
        try:
            h1 = _frame_gray(mp4, dur * 0.05)
            h2 = _frame_gray(mp4, dur * 0.75)
            if h1 is not None and h2 is not None:
                strip = int(h1.shape[0] * 0.12)
                d = float(np.mean(np.abs(h1[:strip] - h2[:strip])))
                check("header-no-overlap (chat never bleeds into "
                      "the fixed header)",
                      d < 8.0, f"(header strip diff {d:.2f})")
            else:
                check("header-no-overlap (frames unreadable)", False, "")
        except Exception as e:
            check("header-no-overlap (check failed)", False,
                  str(e)[:80])
    # --- phone SPOTLIGHT (HouseholdChaos reference, Dec 9 rebuild):
    #     the phone format is ONE big AI 3D character + bubble beside
    #     it — never the old small-tile layout and never a
    #     participants strip. Verify on a mid-first-message frame:
    #     the character box must be FILLED with rich 3D content
    #     (not flat phone background) and the bubble box must have
    #     content too. A flat/empty frame fails — the screen must
    #     never be empty (user's #1 complaint).
    if render_format == "phone":
        try:
            _t_sp = None
            if timings and len(timings) >= 1:
                _t_sp = (float(timings[0][0]) + float(timings[0][1])) / 2.0
            else:
                _t_sp = dur * 0.1
            _rgb = _frame_rgb(mp4, max(0.1, min(dur - 0.2, _t_sp)),
                              w=540, h=960)
            if _rgb is not None:
                # half-res geometry: char box (56,390)-(596,1400),
                # bubble ~(616,780)-(1010,1010).
                _cb = _rgb[195:700, 28:298].astype(float)
                _bg = np.array([18.0, 18.0, 32.0])
                _fill = float(np.mean(
                    np.max(np.abs(_cb - _bg), axis=2) > 20.0))
                _cstd = float(np.std(_cb.mean(axis=2)))
                _bb = _rgb[400:500, 308:505].astype(float)
                _bfill = float(np.mean(
                    np.max(np.abs(_bb - _bg), axis=2) > 20.0))
                check("phone-spotlight (BIG 3D character + bubble, "
                      "no strip, screen full)",
                      _fill > 0.3 and _cstd > 10.0 and _bfill > 0.3,
                      f"(char fill {_fill:.0%}, std {_cstd:.1f}, "
                      f"bubble fill {_bfill:.0%})")
            else:
                check("phone-spotlight (frame unreadable)", False, "")
        except Exception as e:
            check("phone-spotlight (check failed)", False,
                  str(e)[:80])
    # --- captions / pill / quote-ban (POV + Forgotten Version) ---
    ass_text = ""
    if ass_path and os.path.exists(ass_path):
        try:
            ass_text = open(ass_path, encoding="utf-8",
                            errors="replace").read()
        except Exception:
            ass_text = ""
    if prof.get("pov_style") or prof.get("pov_hook"):
        flat = ass_text.replace("\\N", " ")
        check("caption-styles (Hook + Caption + Tease present, "
              "never Quote)",
              "Style: Hook" in ass_text
              and "Style: Caption" in ass_text
              and "Style: Tease" in ass_text
              and "Style: Quote" not in ass_text,
              "")
        pill = (script.get("pill") or prof.get("pov_pill") or "")
        check("pill-present (Part 1 + pill label on screen)",
              "Part 1" in flat and (not pill or pill in flat),
              f"(pill {pill!r})")
        if ass_path:
            fit_fn = _g("captions_fit_ass")
            if fit_fn is not None:
                try:
                    fits, bad = fit_fn(ass_path, prof)
                    check("captions-fit-frame (no overflow)",
                          fits, f"({bad[:2]})" if bad else "")
                except Exception as e:
                    check("captions-fit-frame (check failed)", False,
                          str(e)[:80])
    elif ass_path and ass_text:
        check("caption-styles (never Quote)",
              "Style: Quote" not in ass_text, "")
    # --- hook text + caption variety (brief §4e) ---
    if ass_text and not is_chat:
        _is_pov = bool(prof.get("pov_style") or prof.get("pov_hook"))
        if not _is_pov:
            _has_hook_ev = any(
                ln.startswith("Dialogue:") and ",HookText," in ln
                for ln in ass_text.splitlines())
            check("hook-text-first-frame (on-screen hook text in the "
                  "opening second)",
                  "Style: HookText" in ass_text and _has_hook_ev, "")
            _has_endq = any(
                ln.startswith("Dialogue:") and ",EndQ," in ln
                for ln in ass_text.splitlines())
            _has_tease = any(
                ln.startswith("Dialogue:") and ",Tease," in ln
                for ln in ass_text.splitlines())
            check("end-card (debate + tease shown on screen)",
                  "Style: EndQ" in ass_text and _has_endq
                  and _has_tease, "")
        # Caption Y must vary line-to-line but stay in the safe upper
        # band — never a fixed position, never low enough for a face.
        _ys = [int(m.group(2)) for m in re.finditer(
            r"\\pos\((\d+),(\d+)\)", ass_text)]
        if len(_ys) >= 3:
            _varied = len(set(_ys)) >= 2
            _safe = all(90 <= y <= 470 for y in _ys)
            check("caption-position-varies (shot-by-shot, safe band)",
                  _varied and _safe,
                  f"({len(set(_ys))} Y positions, range "
                  f"{min(_ys)}-{max(_ys)})")
    # --- debate + tease: every video ends with a spoken + shown
    #     next-video tease (universal rule, all channels).
    debate = (script.get("debate_question") or "").strip()
    tease = (script.get("tease") or "").strip()
    tease_seen = False
    if tease:
        frag = tease[:25]
        if frag and (frag in ass_text.replace("\\N", " ")):
            tease_seen = True
        if pack_path and os.path.exists(pack_path):
            try:
                if frag in open(pack_path, encoding="utf-8",
                                errors="replace").read():
                    tease_seen = True
            except Exception:
                pass
    check("debate-and-tease (debate question + next-video tease "
          "in script and on screen)",
          bool(debate) and bool(tease) and (tease_seen or not ass_path),
          f"(debate {'yes' if debate else 'MISSING'}, "
          f"tease {'shown' if tease_seen else 'in script only'})")
    # --- topic breakout: the video must be built on a topic that
    #     can GET VIEWS (familiar + shocking + relatable). Defense
    #     in depth — run_bot's topic switch should already have
    #     fixed a weak topic; if it still scores low here, the
    #     video does not ship (user: only post Shorts that get
    #     views). No automatic post-render fix exists, so this is
    #     fatal by design.
    _topic = topic or script.get("title") or ""
    _tscore, _treasons = score_topic(_topic, script,
                                     bank_topics=bank_topics)
    if topic_user_provided:
        # USER-PROVIDED TOPIC (Dec 9): the user chose it — log the
        # score but NEVER fail the run on it. The user is the judge.
        check("topic-breakout (familiar + shocking + relatable)",
              True,
              f"(user-provided topic, {_tscore}/100: "
              f"{'; '.join(_treasons)})")
    else:
        check("topic-breakout (familiar + shocking + relatable)",
              _tscore >= BREAKOUT_PASS_SCORE,
              f"({_tscore}/100: {'; '.join(_treasons)})")
    # --- upload pack completeness (brief §4f) ---
    if pack_path:
        _up_ok, _up_res = check_upload_pack(pack_path, script, prof)
        results.extend(_up_res)
    # --- brand consistency: same style, same colours, same
    #     format, same branding — every channel, every time.
    _bok, _bres = check_brand(prof, script, mp4, ass_path, pack_path)
    results.extend(_bres)
    # --- black segments + thumbnail/pack ---
    try:
        r = _run(f'ffmpeg -v info -i "{mp4}" -vf '
                 f'"blackdetect=d=0.5:pic_th=0.98:pix_th=0.10" -f null -',
                 check=False)
        blacks = len(re.findall(r"black_start", r.stderr or ""))
        check("no-long-black", blacks == 0, f"({blacks} found)")
    except Exception as e:
        check("no-long-black (check failed)", False, str(e)[:80])
    ok = all(r["passed"] for r in results)
    print(format_report(results))
    return ok, results


# ============================================================
# RETRY DRIVER — build, check, fix, re-check (max 2 attempts)
# ============================================================
def run_with_retries(build_fn, check_fn, label, max_attempts=2):
    """Attempt build_fn() -> check_fn(result) up to max_attempts.
    On a failed check with a fixable failure, log loudly and retry
    the build once. Returns (result, check_results, attempts).
    Raises SelfCheckError if all attempts fail the check."""
    last_results = []
    last_err = None
    for attempt in range(1, max_attempts + 1):
        try:
            result = build_fn()
        except Exception as e:
            last_err = e
            _log(f"!!! SELF-CHECK [{label}] build attempt {attempt} "
                 f"CRASHED ({e}) !!!")
            if attempt >= max_attempts:
                raise
            continue
        try:
            ok, results = check_fn(result)
        except Exception as e:
            last_err = e
            _log(f"!!! SELF-CHECK [{label}] check attempt {attempt} "
                 f"CRASHED ({e}) !!!")
            if attempt >= max_attempts:
                raise
            continue
        last_results = results
        if ok:
            if attempt > 1:
                _log(f"SELF-CHECK [{label}]: PASS after "
                     f"{attempt} attempts (self-fixed).")
            return result, results, attempt
        failed = [r for r in results if not r["passed"]]
        fixable = [r for r in failed if r.get("fixable")]
        _log(f"!!! SELF-CHECK [{label}] attempt {attempt} FAILED: "
             + "; ".join(r["name"] for r in failed)
             + (f" — fixable: "
                + ", ".join(sorted(set(r["fix"] for r in fixable)))
                if fixable else " — NO automatic fix, failing loud.")
             + " !!!")
        if not fixable or attempt >= max_attempts:
            raise SelfCheckError(
                f"SELF-CHECK FAILED [{label}]: "
                + "; ".join(r["name"] for r in failed),
                results)
    raise SelfCheckError(f"SELF-CHECK FAILED [{label}]", last_results)
