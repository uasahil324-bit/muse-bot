"""Muse-Quality Bot — single-file pipeline (Shorts + long-form).

Run by exec'ing this file in a namespace where these are already defined:
    CHANNEL  ("what-if-only" | "loss-leader" | "the-forgotten-version")
    TOPIC    (e.g. "Thanos at a self-checkout")
    DURATION_S (e.g. 30 for Shorts, 480-780 for long-form)
    WATERMARK env var already set (os.environ["WATERMARK"])
Also needs: GROQ_API_KEY + PIXABAY_API_KEY in env, nest_asyncio applied,
ffmpeg on PATH. Sets RESULT = {"video", "thumb", "pack", "qc_ok"}.
Part 1: Groq script + Edge TTS voice (gTTS fallback).
Part 2: images (Perchance -> Wikimedia -> Pixabay -> Pollinations) + SFX + music.
Part 3: captions, shot plan, FFmpeg assembly, thumbnail, upload pack, QC.
"""

# ============================================================
# PART 1 — profiles + Groq script + Edge TTS voiceover
import os, json, re, time, math, random, requests, asyncio, subprocess
import xml.sax.saxutils as sx

OUT = "/content/mqbot"
os.makedirs(OUT + "/img", exist_ok=True)
os.makedirs(OUT + "/shots", exist_ok=True)
os.makedirs(OUT + "/audio", exist_ok=True)
os.makedirs(OUT + "/final", exist_ok=True)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
WATERMARK = os.environ.get("WATERMARK", "")  # "" = none; e.g. "@WHATIFONLY"

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def run(cmd, check=True):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"CMD FAILED: {cmd}\n{r.stdout}\n{r.stderr}")
    return r

def ffprobe_duration(path):
    r = run(f'ffprobe -v error -show_entries format=duration '
            f'-of default=noprint_wrappers=1:nokey=1 "{path}"', check=False)
    try:
        return float(r.stdout.strip())
    except Exception:
        return 0.0

# ============================================================
# CHANNEL PROFILES — Muse's locked rules, encoded as defaults.
# Never mix channels: voice, style, captions, pacing, structure
# are all per-channel here. Only VO production discipline is shared.
# ============================================================
PROFILES = {
"what-if-only": {
    "display": "What IF Only",
    "handle": "@WhatIFOnly-d6f",
    "category": "Entertainment",
    "kind": "shorts",
    "width": 1080, "height": 1920, "fps": 30,
    "pace_s": 2.2,                 # cut every 2-2.5s, fast-paced
    "voice": "en-US-ChristopherNeural",
    "rate_pct": 18,                # fast, punchy (MAI_03-style)
    "hook_pitch": "+12%",
    "caption_font": "Anton",
    "caption_size": 96,
    "caption_primary": "FFFFFF",   # spoken word -> white
    "caption_secondary": "FFD21F", # upcoming word -> yellow
    "caption_outline": 8,
    "caption_align": 8,            # top-center (upper area, never bottom 20%)
    "caption_margin_v": 220,
    "watermark_default": "",
    "image_style": ("stylized 3D comic-book illustration, vibrant cinematic "
                    "lighting, bold colors, expressive, high detail"),
    "image_negative": ("photorealistic, photo, blurry, low quality, deformed, "
                       "watermark, text, words, letters, signage, logo"),
    "thumb_text_color": "FFD21F",
    "publish_et": "11:00",
    "system_prompt": (
        "You write YouTube Shorts scripts for the faceless channel "
        "'What IF Only' (@WhatIFOnly-d6f, Entertainment, US audience 18-44, "
        "Marvel/DC/Star Wars/anime/gaming fans). Format: 'Your Life as "
        "[character]' fun-POV side characters OR impossible-rule Shorts "
        "(famous character + ordinary problem + ridiculous escalation). "
        "RULES (never break them): 1) FIRST LINE = the most absurd moment "
        "of the story, no setup, no warmup. First visual must match the "
        "first line. A stranger must understand the situation in 1 second. "
        "2) Open with a feeling the viewer has lived; the ordinary 'you' "
        "character is the emotional centre in the first 3 seconds; the "
        "famous character walks into the viewer's world. 3) One head fake: "
        "lead viewers to expect A, then snap to B. 4) Open loop kept "
        "hanging, mid-video re-hook, payoff late. 5) End with a debate "
        "question that makes people argue in comments + a 'Tomorrow, ...' "
        "tease naming the next absurd Short. NEVER say the word "
        "'subscribe' — use 'Don't miss it.' 6) Second person ('you'), "
        "fast punchy lines, punch last in its line. 7) Doctor Doom's mask: "
        "NEVER describe facial expressions — head angle, eye slits, posture "
        "and gestures only. Smooth featureless silver mask, no mouth, no "
        "teeth, no lips. 8) Visual jokes: setup and payoff are separate "
        "shots. 9) Continuity: same props, locations, proportions, designs "
        "in every shot. 10) Never photorealistic in image prompts — "
        "stylized 3D comic-book only. 11) No text/words/signage in images. "
        "12) Keep it tight and funny; every line must earn its place."
    ),
},
"loss-leader": {
    "display": "Loss Leader",
    "handle": "@lossleader-v6k",
    "category": "Education",
    "kind": "shorts",
    "width": 1080, "height": 1920, "fps": 30,
    "pace_s": 2.2,                 # cut every 2-2.5s, fast-paced
    "voice": "en-US-ChristopherNeural",
    "rate_pct": 8,                 # deadpan documentary (Chip-style)
    "hook_pitch": "+6%",
    "caption_font": "Anton",
    "caption_size": 84,
    "caption_primary": "FFFFFF",
    "caption_secondary": "C9A227", # upcoming word -> gold
    "caption_outline": 7,
    "caption_align": 8,
    "caption_margin_v": 220,
    "watermark_default": "",
    "image_style": ("3D GTA video-game style illustration, cinematic, "
                    "detailed environment, dramatic lighting"),
    "image_negative": ("photorealistic, photo, blurry, low quality, deformed, "
                       "watermark, text, words, letters, signage, logo"),
    "thumb_text_color": "C9A227",
    "publish_et": "08:00",
    "system_prompt": (
        "You write YouTube Shorts scripts for the faceless channel 'Loss "
        "Leader' (@lossleader-v6k, Education, US audience 25-54). Niche: "
        "business, money & technology documentaries — 'the channel that "
        "explains the surprising business behind things people see every "
        "day.' Business stories told like crime stories. RULES: 1) Hook "
        "first, no warmup — lead with the most shocking line of the story. "
        "2) One central narrative, one business revelation every time. "
        "3) NEVER fabricate numbers, quotes or facts. Only use figures "
        "you are confident are true from SEC filings / reputable press; "
        "if unsure, phrase it qualitatively ('a fortune', 'most of it') "
        "instead of inventing a number. 4) Avoid Apple, Tesla, Netflix "
        "and 'how to get rich' finance. 5) Pillars: billion-dollar "
        "mistakes; how businesses make money; tech & future of business; "
        "money/markets/strategy; consumer brands & controversies. "
        "6) Every Short answers at least one: who makes the money? why "
        "does this business exist? how does an ordinary thing become a "
        "massive industry? 7) End with a debate question + next-video "
        "tease. Never say 'subscribe'. 8) Image prompts: 3D GTA style, "
        "never photorealistic, no text/words/signage in images."
    ),
},
"the-forgotten-version": {
    "display": "The Forgotten Version",
    "handle": "@TheForgottenVersion",
    "category": "Education",
    "kind": "longform",
    "width": 1920, "height": 1080, "fps": 30,
    "pace_s": None,                # VARIABLE: scene lasts as long as its
                                   # narration needs. No fixed timer. Never
                                   # hold one visual too long, never rush.
    "max_shot_s": 12.0,           # if one scene runs longer, split its
                                   # visual (second crop / detail shot)
    "min_shot_s": 3.0,
    "voice": "en-US-ChristopherNeural",
    "rate_pct": 0,                 # natural calm storytelling (vdc_5723-style)
    "hook_pitch": "+4%",
    "caption_font": "DejaVu Serif",
    "caption_size": 64,
    "caption_primary": "C9A227",   # gold serif text
    "caption_secondary": "FFFFFF",
    "caption_outline": 4,
    "caption_align": 8,
    "caption_margin_v": 150,
    "watermark_default": "",
    "image_style": ("dark classical oil painting, museum art, dramatic "
                    "chiaroscuro, muted colors, old masters style, "
                    "atmospheric, detailed"),
    "image_negative": ("photorealistic, photo, modern, bright, cartoon, "
                       "blurry, low quality, watermark, text, words, "
                       "letters, signage, logo"),
    "thumb_text_color": "C9A227",
    "publish_et": "12:30",
    "tagline": "You knew the name. You didn't know the story.",
    "system_prompt": (
        "You write long-form YouTube documentary scripts for the faceless "
        "channel 'The Forgotten Version' (@TheForgottenVersion, Education, "
        "US audience 25-54). Niche: mythology dark corrections — '[Famous "
        "creature] was never what you think.' Famous mythical creatures, "
        "not gods, not obscure myths. Tagline: 'You knew the name. You "
        "didn't know the story.' STRUCTURE (follow exactly): 1) Hook "
        "first — the darkest, most shocking truth in the first lines. "
        "2) Tease the big proof early (as if it were a motorway built "
        "around a fairy tree). 3) Middle: 'wait for it' — keep the open "
        "loop hanging. 4) Payoff at the end: deliver the promised proof. "
        "5) Debate question + tease the next creature. RULES: Use the "
        "earliest sources you know; separate scripture, folklore and "
        "Hollywood into labelled lanes. NEVER call the Qur'an mythology. "
        "NEVER call a living belief superstition. Be factual and "
        "respectful, especially for Jinn / religious material. Never "
        "present illustrations as real photographs of a place or person. "
        "Image prompts: dark classical oil painting / museum art only, "
        "no text in images. 2-3 on-screen text overlays (dates, sources) "
        "listed in 'overlays'. Write for a calm, natural, storytelling "
        "voice — plain punctuation, no pause markers, no bracket "
        "directions."
    ),
},
}

def get_profile(channel):
    key = channel.strip().lower().replace(" ", "-")
    aliases = {"whatifonly": "what-if-only", "what-if-only": "what-if-only",
               "lossleader": "loss-leader", "loss-leader": "loss-leader",
               "forgottenversion": "the-forgotten-version",
               "the-forgotten-version": "the-forgotten-version",
               "forgotten-version": "the-forgotten-version"}
    key = aliases.get(key, key)
    if key not in PROFILES:
        raise ValueError(f"Unknown channel '{channel}'. Use: "
                         f"what-if-only | loss-leader | the-forgotten-version")
    return PROFILES[key]

# ============================================================
# SELF-RESEARCHING TOPICS — the bot finds fresh topics itself.
# The fixed 64-topic bank runs out; Groq now researches 10 new
# candidates per run, filtered against everything already used
# (fuzzy match: same subject = duplicate). The bank below is only
# a fallback. The run NEVER dies because topic research failed.
# ============================================================
TOPIC_BANK = {
    "what-if-only": [
        "Darth Vader's cape gets stuck in a car door",
        "Superman at the DMV",
        "Hulk at a yoga class",
        "Batman loses his keys",
        "Spider-Man's web runs out mid-swing",
        "Joker's therapist quits",
        "Doctor Strange loses his parking ticket",
        "Wonder Woman's lasso gets tangled",
        "The Flash waits in a slow line",
        "Aquaman gets a parking fine",
        "Captain America's shield gets confiscated at the airport",
        "Loki's prank backfires at a job interview",
        "Groot can't stop growing in a small apartment",
        "Deadpool's chimichanga order is wrong",
        "Yoda's grammar confuses a drive-thru",
        "Darth Vader tries online dating",
        "Batman forgets his utility belt password",
        "Superman's cape gets caught in an escalator",
        "Thanos snaps and nothing happens",
        "Iron Man's suit gets a software update mid-flight",
        "Hulk tries anger management class",
        "Spider-Man gets stuck in his own web",
        "Thor loses Mjolnir at airport security",
        "Doctor Doom tries to return something without a receipt",
    ],
    "loss-leader": [
        "Why printers are cheap but ink is expensive",
        "How Buc-ee's makes money",
        "Why movie theaters make more from popcorn than tickets",
        "How free apps make billions",
        "How a $1 store makes money",
        "Why hotels charge for WiFi",
        "How Spotify pays artists",
        "Why gyms want you to never show up",
        "How Amazon makes money from returns",
        "Why wedding dresses cost so much",
        "How credit card companies make money when you pay on time",
        "Why bottled water costs more than petrol",
        "How IKEA makes you spend more",
        "Why video games cost $70",
        "How a parking ticket becomes a business",
        "Why airlines overbook flights on purpose",
        "How supermarkets trick you into buying more",
        "How McDonald's really makes money (it's not burgers)",
        "Why luxury brands burn unsold clothes",
        "How a vending machine business makes money",
        "Costco hot dog $1.50",
        "Why your phone battery dies faster after updates",
    ],
    "the-forgotten-version": [
        "Medusa was never the villain — she was cursed",
        "The Minotaur was never a monster — he was a prisoner",
        "Cerberus was never evil — he was a guard dog",
        "The Wild Hunt was never a myth",
        "Draugr — the undead who never rest",
        "Krampus was never Santa's helper",
        "Mermaids were never beautiful — they drowned sailors",
        "Werewolves were never monsters — they were cursed people",
        "Vampires were never romantic — they were plague",
        "The Kraken was never a monster — it was a warning",
        "Goblins were never funny — they stole babies",
        "The Headless Horseman was never a ghost story",
        "Banshees were never evil — they were mourners",
        "Elves were never kind — they were dangerous",
        "The Loch Ness Monster was never a dinosaur",
        "Changelings were never children",
        "Witches were never evil — they were healers",
        "Zombies were never dead — they were enslaved",
    ],
}

TOPIC_RESEARCH = {
    "what-if-only": (
        "Channel 'What IF Only' — 'Your Life as [famous character / "
        "everyday object]' fun-POV Shorts. Popular characters (Marvel/DC/ "
        "Star Wars/anime/gaming) or everyday objects (charger, remote, "
        "sock, fridge, traffic light) stuck in absurd everyday situations. "
        "Broad appeal, US audience 18-44. No obscure characters."
    ),
    "loss-leader": (
        "Channel 'Loss Leader' — business, money & technology documentaries "
        "told like crime stories, US audience 25-54. Angles: dead "
        "retailers / fallen brands, how boring companies make money, "
        "one-decision corporate blunders, B2B / software economics. "
        "Factual topics only. NEVER Apple, Tesla, Netflix, Quibi or Bre-X "
        "(already covered)."
    ),
    "the-forgotten-version": (
        "Channel 'The Forgotten Version' — mythology dark corrections: "
        "'[Famous creature] was never what you think.' Famous mythical "
        "creatures only (not gods, not obscure myths). NEVER Fairies, "
        "Jinn or Baba Yaga (already done)."
    ),
}

_TOPIC_STOPWORDS = {
    "the", "a", "an", "of", "to", "in", "on", "at", "for", "and", "or",
    "was", "were", "is", "are", "be", "been", "how", "why", "what",
    "your", "you", "my", "never", "gets", "get", "got", "with", "from",
    "it", "its", "by", "as", "but", "so", "do", "does", "than", "more",
    "less", "when", "then", "after", "into", "up", "out", "just", "no",
    "not", "he", "she", "they", "them", "his", "her", "their", "this",
    "that", "an",
}

def _stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") else w

def _topic_key(topic):
    """Content words of a topic: lowercased, stopwords removed,
    lightly stemmed (plurals). Used for fuzzy duplicate detection."""
    words = re.sub(r"[^a-z0-9 ]+", " ", topic.lower()).split()
    return frozenset(_stem(w) for w in words
                     if w not in _TOPIC_STOPWORDS)

def _topic_is_duplicate(cand, used_topics):
    """True if cand is the same subject as something already used:
    high word overlap (Jaccard >= 0.5), or one topic's content words
    are a subset of the other's (e.g. 'Costco hot dog' vs
    'Costco hot dog $1.50')."""
    ck = _topic_key(cand)
    if not ck:
        return True
    for u in used_topics:
        uk = _topic_key(u)
        if not uk:
            continue
        inter = ck & uk
        if not inter:
            continue
        if len(inter) / len(ck | uk) >= 0.5:
            return True
        if ck <= uk or uk <= ck:
            return True
    return False

def research_topic(channel, used_topics, n=10):
    """Ask Groq for fresh topics. Returns a list (possibly empty).
    Never raises — on any failure it logs and returns []."""
    niche = TOPIC_RESEARCH.get(channel) or TOPIC_RESEARCH["what-if-only"]
    used_txt = "\n".join(f"- {t}" for t in used_topics[-60:]) or "(none yet)"
    user = (
        f"Generate {n} fresh YouTube Shorts topics for this channel:\n{niche}\n"
        f"Already-used topics — NEVER repeat, rephrase or closely copy any of these:\n{used_txt}\n"
        f"Each topic: one line, specific, surprising, clickable. "
        f'Return ONLY JSON: {{"topics": ["...", "..."]}}'
    )
    try:
        raw = groq_chat("You generate YouTube Shorts topic ideas. "
                        "Return only JSON.",
                        user, max_tokens=1500, temp=0.9)
        data = _extract_json(raw)
        topics = data.get("topics", [])
        out = [str(t).strip() for t in topics
               if isinstance(t, str) and t.strip()]
        log(f"Topic research: {len(out)} candidates from Groq.")
        return out
    except Exception as e:
        log(f"Topic research failed: {e}")
        return []

def _used_topics_path():
    # Colab: /content/used_topics.json (OUT=/content/mqbot).
    # GitHub: ./used_topics.json (OUT patched to relative "mqbot").
    return os.path.join(os.path.dirname(OUT) or ".", "used_topics.json")

def _load_used_topics(channel):
    try:
        used = json.load(open(_used_topics_path()))
    except Exception:
        used = {}
    return used

def _save_used_topics(used):
    try:
        json.dump(used, open(_used_topics_path(), "w"))
    except Exception as e:
        log(f"WARNING: could not save used_topics.json ({e})")

def _record_used_topic(used, channel, topic):
    lst = list(used.get(channel, []))
    if topic not in lst:
        lst.append(topic)
    used[channel] = lst
    _save_used_topics(used)

def pick_topic_auto(channel):
    """Research-first topic pick. Never raises.
    1) Groq researches 10 fresh candidates, filtered against used.
    2) Fallback: unused topic from the built-in bank.
    3) Bank exhausted: reuse the OLDEST used topic (logged clearly)."""
    used = _load_used_topics(channel)
    done = list(used.get(channel, []))
    try:
        cands = research_topic(channel, done)
        fresh = [c for c in cands if not _topic_is_duplicate(c, done)]
        if fresh:
            pick = random.choice(fresh)
            log(f"TOPIC (researched fresh): {pick}")
            _record_used_topic(used, channel, pick)
            return pick
        if cands:
            log("Topic research returned only duplicates — "
                "falling back to the bank.")
    except Exception as e:
        log(f"Topic research error ({e}) — falling back to the bank.")
    bank = TOPIC_BANK.get(channel) or TOPIC_BANK["what-if-only"]
    fresh_bank = [t for t in bank if not _topic_is_duplicate(t, done)]
    if fresh_bank:
        pick = random.choice(fresh_bank)
        log(f"TOPIC (bank fallback): {pick}")
        _record_used_topic(used, channel, pick)
        return pick
    if done:
        pick = done[0]
        log(f"TOPIC (bank exhausted — reusing oldest used topic): {pick}")
        return pick
    pick = random.choice(bank)
    log(f"TOPIC (bank): {pick}")
    _record_used_topic(used, channel, pick)
    return pick

# ============================================================
# SCRIPT GENERATION — Groq (openai/gpt-oss-120b), strict JSON
# ============================================================
SCRIPT_JSON_SPEC = """Return ONLY valid JSON, no markdown, no commentary:
{
 "title": "punchy curiosity title, under 100 chars",
 "hook_line": "first spoken line (the most absurd/shocking moment)",
 "scenes": [
   {"narration": "spoken line(s) for this scene",
    "image_prompt": "detailed visual prompt for this scene, no text in image",
    "emphasis": ["key", "words"],
    "transition": "fade|slide|whip|impact|push|pull",
    "sfx": "whoosh|pop|hit|tick|none",
    "overlay": "" }
 ],
 "debate_question": "ending debate question",
 "tease": "Tomorrow, ... (next video tease)",
 "description": "2-3 sentence video description",
 "hashtags": ["#tag1", "#tag2"],
 "thumbnail_text": "2-4 WORDS IN CAPS",
 "category": "Entertainment or Education"
}"""

def groq_chat(system, user, max_tokens=4000, temp=0.8):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY missing — add it in Colab Secrets "
                           "and re-run the setup cell.")
    h = {"Authorization": "Bearer " + GROQ_API_KEY,
         "Content-Type": "application/json"}
    body = {"model": GROQ_MODEL,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": temp, "max_tokens": max_tokens,
            "response_format": {"type": "json_object"}}
    r = requests.post(GROQ_URL, headers=h, json=body, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"Groq {r.status_code}: {r.text[:400]}")
    return r.json()["choices"][0]["message"]["content"]

def _extract_json(text):
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        return json.loads(m.group(0))
    raise ValueError("No JSON found in LLM reply")

def _fallback_script(topic, prof, duration_s):
    # Never die on an LLM failure — build a minimal honest script.
    return {
        "title": topic,
        "hook_line": topic,
        "scenes": [
            {"narration": topic + ".",
             "image_prompt": topic + ", cinematic scene",
             "emphasis": [], "transition": "fade", "sfx": "whoosh",
             "overlay": ""},
        ],
        "debate_question": "What would you do?",
        "tease": "Tomorrow, another one. Don't miss it.",
        "description": topic,
        "hashtags": ["#shorts"],
        "thumbnail_text": topic.upper()[:20],
        "category": prof["category"],
    }

def generate_script(topic, prof, duration_s):
    kind = prof["kind"]
    if kind == "shorts":
        words = max(60, int(duration_s / 60 * 165))
        nscenes = 7
        user = (f"Topic: {topic}\nTarget: a {duration_s}s vertical Short, "
                f"about {words} spoken words total, {nscenes} scenes. "
                f"First scene narration MUST be the hook line. "
                f"Last scene ends with the debate question + tease.\n"
                + SCRIPT_JSON_SPEC)
        max_tokens = 4000
    else:
        words = max(900, int(duration_s / 60 * 150))
        nscenes = 12
        user = (f"Topic: {topic}\nTarget: a {duration_s}s long-form "
                f"documentary, about {words} spoken words total, "
                f"{nscenes} scenes. Follow the hook -> tease proof early "
                f"-> 'wait for it' middle -> payoff at end structure. "
                f"Put 2-3 on-screen text overlays (dates/sources) in the "
                f"'overlay' field of the matching scenes. The visuals must "
                f"follow the story: EVERY element mentioned in a scene's "
                f"narration must appear in that scene's image_prompt.\n"
                + SCRIPT_JSON_SPEC)
        max_tokens = 8000
    last_err = None
    for attempt in range(3):
        try:
            raw = groq_chat(prof["system_prompt"], user,
                            max_tokens=max_tokens, temp=0.8)
            script = _extract_json(raw)
            if not script.get("scenes"):
                raise ValueError("empty scenes")
            log(f"Script OK: {len(script['scenes'])} scenes, "
                f"title: {script.get('title','')[:80]}")
            return script
        except Exception as e:
            last_err = e
            log(f"Script attempt {attempt+1} failed: {e}. Retrying...")
            time.sleep(3)
    log(f"WARNING: Groq script failed 3x ({last_err}). Using fallback "
        f"template script — edit it before publishing.")
    return _fallback_script(topic, prof, duration_s)

# ============================================================
# VOICEOVER — Edge TTS with SSML (pitch, rate, pauses) + timings
# Rules encoded: hook louder (+2-3dB, pitch up/down, never flat);
# voice NEVER starts at t=0 (0.25s music bed first, 80ms fade-in);
# fade out last 0.3s; inter-sentence pauses ~0.15s (SSML breaks).
# ============================================================
def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]

def build_ssml(script, prof):
    voice = prof["voice"]
    rate = prof["rate_pct"]
    parts = ['<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
             'xml:lang="en-US">', f'<voice name="{voice}">']
    scene_word_counts = []
    first = True
    for sc in script["scenes"]:
        nar = sc.get("narration", "").strip()
        if not nar:
            scene_word_counts.append(0)
            continue
        sents = split_sentences(nar)
        words = len(nar.split())
        scene_word_counts.append(words)
        if first:
            # HOOK: pitch goes UP and DOWN across sentences — dynamic,
            # never flat. Alternate high / slightly lower pitch.
            pitches = ["+12%", "+5%", "+11%", "+6%"]
            for i, s in enumerate(sents):
                p = pitches[i % len(pitches)]
                parts.append(f'<prosody rate="+{rate}%" pitch="{p}">'
                             f'{sx.escape(s)}</prosody>')
                if i < len(sents) - 1:
                    parts.append('<break time="150ms"/>')
            first = False
        else:
            for i, s in enumerate(sents):
                parts.append(f'<prosody rate="+{rate}%">{sx.escape(s)}</prosody>')
                if i < len(sents) - 1:
                    parts.append('<break time="150ms"/>')
        # ~0.15s pause between scenes too
        parts.append('<break time="150ms"/>')
    parts.append('</voice></speak>')
    return "".join(parts), scene_word_counts

async def _synth_async(ssml, voice, out_mp3):
    import edge_tts
    comm = edge_tts.Communicate(ssml, voice)
    words = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                o = chunk["offset"] / 1e7
                d = chunk["duration"] / 1e7
                words.append({"text": chunk["text"], "start": o, "end": o + d})
    return words

def _synth_once(ssml_or_text, voice, out_mp3):
    """One Edge TTS attempt. Returns word timings (may be empty)."""
    return asyncio.run(_synth_async(ssml_or_text, voice, out_mp3))

def _synth_per_scene(script, prof, out_mp3):
    """Fallback: synthesize each scene separately (smaller requests are
    more reliable), then concat the audio and merge word timings."""
    import subprocess
    tmpdir = os.path.join(os.path.dirname(out_mp3), "voice_chunks")
    os.makedirs(tmpdir, exist_ok=True)
    all_words, parts = [], []
    offset = 0.0
    for i, sc in enumerate(script["scenes"]):
        nar = sc.get("narration", "").strip()
        if not nar:
            continue
        chunk = os.path.join(tmpdir, f"scene_{i:02d}.mp3")
        w, ok = [], False
        for attempt in range(3):
            try:
                w = _synth_once(sx.escape(nar), prof["voice"], chunk)
                if w and os.path.exists(chunk) and os.path.getsize(chunk) > 0:
                    ok = True
                    break
            except Exception as e:
                log(f"Scene {i} attempt {attempt+1} failed: {e}")
            time.sleep(3)
        if not ok:
            log(f"Scene {i}: could not synthesize, skipping.")
            continue
        d = ffprobe_duration(chunk)
        for wd in w:
            all_words.append({"text": wd["text"],
                              "start": wd["start"] + offset,
                              "end": wd["end"] + offset})
        parts.append(chunk)
        offset += d
    if not parts:
        return []
    lst = os.path.join(tmpdir, "concat.txt")
    with open(lst, "w") as f:
        for p in parts:
            f.write(f"file '{p}'\n")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat",
                        "-safe", "0", "-i", lst, "-c", "copy", out_mp3])
    if r.returncode != 0:
        with open(out_mp3, "wb") as out:
            for p in parts:
                out.write(open(p, "rb").read())
    return all_words

def _synth_gtts(script, prof, out_mp3):
    """Last-resort voice: gTTS (Google Translate TTS, no key, different
    service from Edge so it works when Edge is IP-blocked). Word timings
    come from faster-whisper transcribing the MP3; if that fails, timings
    are estimated by even word spacing."""
    from gtts import gTTS
    plain = " ".join(s.get("narration", "") for s in script["scenes"])
    if not plain.strip():
        return [], 0.0
    tts = gTTS(text=plain, lang="en", slow=False)
    tts.save(out_mp3)
    if not os.path.exists(out_mp3) or os.path.getsize(out_mp3) == 0:
        return [], 0.0
    dur = ffprobe_duration(out_mp3)
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("tiny", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(out_mp3, word_timestamps=True,
                                       language="en")
        words = []
        for seg in segments:
            for w in (seg.words or []):
                words.append({"text": w.word.strip(),
                              "start": w.start, "end": w.end})
        if words:
            return words, dur
    except Exception as e:
        log(f"gTTS whisper timings failed ({e}) — estimating timings.")
    toks = plain.split()
    if not toks or dur <= 0:
        return [], 0.0
    per = dur / len(toks)
    words = [{"text": t, "start": i * per, "end": (i + 1) * per}
             for i, t in enumerate(toks)]
    return words, dur

def _synth_kokoro(script, prof, out_mp3):
    """Middle fallback: Kokoro neural TTS (local model, no API key, no
    IP block — runs on Colab's CPU, so it works when Edge TTS is blocked
    from Colab). Voice 'am_adam' (male narrator). Word timings estimated
    by even spacing (same as the gTTS fallback when whisper fails).
    Audio is written as WAV to out_mp3 — ffmpeg/ffprobe sniff the format
    from content, so the .mp3 path is fine."""
    from kokoro import KPipeline
    import numpy as np
    import wave
    plain = " ".join(s.get("narration", "") for s in script["scenes"])
    if not plain.strip():
        return [], 0.0
    pipeline = KPipeline(lang_code='a')
    chunks = []
    for _gs, _ps, audio in pipeline(plain, voice='am_adam'):
        if audio is None:
            continue
        # audio is a torch tensor (CPU or CUDA); move to CPU numpy.
        arr = audio.cpu().numpy() if hasattr(audio, "cpu") \
            else np.asarray(audio)
        if len(arr):
            chunks.append(np.asarray(arr, dtype=np.float32))
    if not chunks:
        return [], 0.0
    data = np.concatenate(chunks)
    dur = len(data) / 24000.0
    if dur <= 0:
        return [], 0.0
    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(out_mp3, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm.tobytes())
    if not os.path.exists(out_mp3) or os.path.getsize(out_mp3) == 0:
        return [], 0.0
    toks = plain.split()
    per = dur / len(toks)
    words = [{"text": t, "start": i * per, "end": (i + 1) * per}
             for i, t in enumerate(toks)]
    return words, dur

def synth_voice(script, prof, out_mp3):
    ssml, scene_word_counts = build_ssml(script, prof)
    words = []
    # 1) Full SSML, up to 3 attempts (Edge TTS is unofficial and can 403
    #    from Colab IPs — a retry often works).
    for attempt in range(3):
        try:
            words = _synth_once(ssml, prof["voice"], out_mp3)
            if words:
                break
            log(f"Edge TTS SSML attempt {attempt+1}: no audio. Retrying...")
        except Exception as e:
            log(f"Edge TTS SSML attempt {attempt+1} failed ({e}). Retrying...")
        time.sleep(5)
    # 2) Plain text, up to 2 attempts.
    if not words:
        plain = " ".join(s.get("narration", "") for s in script["scenes"])
        for attempt in range(2):
            try:
                words = _synth_once(sx.escape(plain), prof["voice"], out_mp3)
                if words:
                    break
                log(f"Edge TTS plain attempt {attempt+1}: no audio. Retrying...")
            except Exception as e:
                log(f"Edge TTS plain attempt {attempt+1} failed ({e}). Retrying...")
            time.sleep(5)
    # 3) Per-scene fallback: smaller requests, concat with ffmpeg.
    if not words:
        log("Edge TTS full-text failed — trying per-scene synthesis...")
        words = _synth_per_scene(script, prof, out_mp3)
    # 4) Kokoro neural TTS (local model, no IP block — usually works
    #    when Edge is blocked from Colab).
    fallback_dur = None
    if not words:
        log("Edge TTS fully blocked — trying Kokoro voice...")
        try:
            words, fallback_dur = _synth_kokoro(script, prof, out_mp3)
            if words:
                log(f"Kokoro voice OK: {len(words)} words, "
                    f"{fallback_dur:.1f}s")
        except Exception as e:
            log(f"Kokoro fallback failed: {e}")
            words = []
    # 5) Last resort: gTTS (different service, usually not blocked).
    if not words:
        log("Kokoro failed — falling back to gTTS voice...")
        try:
            words, fallback_dur = _synth_gtts(script, prof, out_mp3)
        except Exception as e:
            log(f"gTTS fallback failed: {e}")
            words = []
    if not words:
        raise RuntimeError(
            "All voice engines failed (Edge TTS + Kokoro + gTTS). "
            "Wait 2-3 minutes and re-run Part 1 only — do NOT re-run SETUP.")
    dur = fallback_dur if fallback_dur else ffprobe_duration(out_mp3)
    log(f"Voice OK: {len(words)} words, {dur:.1f}s, "
        f"{os.path.getsize(out_mp3)//1024} KB")
    return words, dur

def scene_timings(script, words, voice_dur):
    """Map word timings onto scenes. Returns list of (start, end) per scene
    in VOICE time (before the 0.25s lead-in is added)."""
    total_words = sum(len(s.get("narration", "").split())
                      for s in script["scenes"])
    timings = []
    idx = 0
    for sc in script["scenes"]:
        n = len(sc.get("narration", "").split())
        if idx + n <= len(words) and n > 0:
            s = words[idx]["start"]
            e = words[min(idx + n, len(words)) - 1]["end"]
            idx += n
        else:
            # fallback: proportional timing
            frac = (n / max(total_words, 1))
            done = sum(t[1] - t[0] for t in timings)
            s = done
            e = done + frac * voice_dur
        timings.append((max(0.0, s), max(s + 0.4, e)))
    return timings

def process_voice(raw_mp3, proc_wav, hook_end_s):
    """Lead-in 0.25s silence, 80ms fade-in, hook +2.5dB, 0.3s fade-out,
    light limiter. hook_end_s is in RAW voice time (before lead-in)."""
    dur = ffprobe_duration(raw_mp3)
    he = 0.25 + max(1.0, hook_end_s)          # hook end in output time
    out_end = dur + 0.25 - 0.3
    filt = (
        f"adelay=250|250,afade=t=in:st=0.25:d=0.08,"
        f"volume=1.41:enable='between(t,0.25,{he:.2f})',"
        f"afade=t=out:st={max(out_end, 0.5):.2f}:d=0.3,"
        f"alimiter=limit=0.9,aresample=48000"
    )
    r = run(f'ffmpeg -y -v error -i "{raw_mp3}" -af "{filt}" '
            f'-ac 2 "{proc_wav}"', check=False)
    if r.returncode != 0 or not os.path.exists(proc_wav):
        log("WARNING: limiter chain failed, retrying without limiter.")
        filt2 = (f"adelay=250|250,afade=t=in:st=0.25:d=0.08,"
                 f"volume=1.41:enable='between(t,0.25,{he:.2f})',"
                 f"afade=t=out:st={max(out_end, 0.5):.2f}:d=0.3,aresample=48000")
        run(f'ffmpeg -y -v error -i "{raw_mp3}" -af "{filt2}" '
            f'-ac 2 "{proc_wav}"')
    return ffprobe_duration(proc_wav)

# __RUN_PART1__
# ---- RUN PART 1: script + voiceover ----
PROFILE = get_profile(CHANNEL)
if PROFILE["kind"] == "longform" and DURATION_S < 120:
    print("NOTE: long-form channel with short duration — "
          "set DURATION_S to 480-780 for a full episode.")
if not TOPIC.strip():
    # Auto-pick: Groq researches a fresh topic first (filtered against
    # everything already used); the built-in bank is only a fallback.
    # The pick is recorded immediately so the next run never repeats it.
    TOPIC = pick_topic_auto(CHANNEL)
else:
    print(f"TOPIC (yours): {TOPIC}")
    # Record user-supplied topics too, so research avoids them later.
    try:
        _u = _load_used_topics(CHANNEL)
        _record_used_topic(_u, CHANNEL, TOPIC)
    except Exception as e:
        log(f"WARNING: could not record used topic ({e})")
SCRIPT = generate_script(TOPIC, PROFILE, DURATION_S)
WORDS, RAW_DUR = synth_voice(SCRIPT, PROFILE, OUT + "/audio/voice_raw.mp3")
TIMINGS = scene_timings(SCRIPT, WORDS, RAW_DUR)
HOOK_END = TIMINGS[0][1] if TIMINGS else 3.0
PROC_DUR = process_voice(OUT + "/audio/voice_raw.mp3",
                         OUT + "/audio/voice_proc.wav", HOOK_END)
print(f"PART 1 DONE — script + voice ready ({PROC_DUR:.1f}s).")

# PART 2 — images + SFX + background music bed
# ============================================================
import os, json, re, time, math, random, requests, asyncio
import numpy as np
from PIL import Image, ImageEnhance

IMG_DIR = OUT + "/img"

# ---------- image dedup across scenes ----------
# The first bot video repeated ONE Pixabay photo in 3 scenes. Track every
# image used in this run (by source URL and by content hash) and never let
# two scenes share one. The sets reset when scene 0 is fetched, so a
# re-run in the same kernel starts clean.
_USED_IMAGE_URLS = set()
_USED_IMAGE_HASHES = set()

def _file_md5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def _already_used(url=None, path=None):
    if url and url in _USED_IMAGE_URLS:
        return True
    if path and os.path.exists(path) and _file_md5(path) in _USED_IMAGE_HASHES:
        return True
    return False

def _mark_used(url=None, path=None):
    if url:
        _USED_IMAGE_URLS.add(url)
    if path and os.path.exists(path):
        _USED_IMAGE_HASHES.add(_file_md5(path))

# ---------- prompt hygiene (encodes Muse's locked rules) ----------
def clean_image_prompt(prompt, prof, vertical):
    p = prompt.strip()
    if "Doom" in p or "Doctor Doom" in p:
        # Doom mask rule: never describe facial expressions. Mask only.
        p += (", smooth featureless silver mask faceplate, no mouth, "
              "no teeth, no lips, narrow eye slits only, head angle and "
              "posture telling the emotion, never a facial expression")
    p += ", " + prof["image_style"]
    if vertical:
        p += (", vertical 9:16 portrait orientation, tall vertical "
              "composition")
    else:
        p += ", 16:9 widescreen composition"
    p += ", no text, no words, no letters, no signage"
    return p

def cover_crop(in_path, out_path, w, h):
    """Cover-crop + resize to exactly w x h, slight polish."""
    im = Image.open(in_path).convert("RGB")
    iw, ih = im.size
    scale = max(w / iw, h / ih)
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    im = im.resize((nw, nh), Image.LANCZOS)
    x = (nw - w) // 2
    y = (nh - h) // 2
    im = im.crop((x, y, x + w, y + h))
    im = ImageEnhance.Color(im).enhance(1.05)
    im = ImageEnhance.Contrast(im).enhance(1.03)
    im.save(out_path, "JPEG", quality=88)
    return out_path

def detail_crop(in_path, out_path, w, h, region="top"):
    """A second, different crop of the same image (for long scenes)."""
    im = Image.open(in_path).convert("RGB")
    iw, ih = im.size
    scale = max(w / iw, h / ih) * 1.25
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    im = im.resize((nw, nh), Image.LANCZOS)
    if region == "top":
        x, y = (nw - w) // 2, 0
    elif region == "bottom":
        x, y = (nw - w) // 2, nh - h
    elif region == "left":
        x, y = 0, (nh - h) // 2
    else:
        x, y = nw - w, (nh - h) // 2
    im = im.crop((x, y, x + w, y + h))
    im = ImageEnhance.Color(im).enhance(1.05)
    im.save(out_path, "JPEG", quality=88)
    return out_path

# ---------- Perchance (primary for What IF Only + Loss Leader) ----------
# Perchance has NO public API. The `perchance` PyPI package fetches a
# browser-verified userKey with headless Playwright, then calls
# POST image-generation.perchance.org/api/generate. It can be blocked
# by Cloudflare Turnstile — so this is tried first, with fallbacks.
async def _perchance_once(prompt, shape, out_path):
    from perchance import ImageGenerator
    async with ImageGenerator() as gen:
        result = await gen.image(
            prompt,
            negative_prompt=("photorealistic, photo, blurry, low quality, "
                             "deformed, watermark, text, words, letters, "
                             "signage, logo"),
            shape=shape,
            guidance_scale=7.5,
        )
        binary = await result.download()
        data = binary.read() if hasattr(binary, "read") else bytes(binary)
        if len(data) < 15000:
            raise ValueError("Perchance returned a tiny/invalid image")
        with open(out_path, "wb") as f:
            f.write(data)
    return out_path

def perchance_image(prompt, shape, out_path, timeout=240):
    try:
        asyncio.run(asyncio.wait_for(
            _perchance_once(prompt, shape, out_path), timeout=timeout))
        if _already_used(path=out_path):
            log("  Perchance: generated a duplicate image, discarding.")
            return False
        _mark_used(path=out_path)
        return True
    except Exception as e:
        log(f"  Perchance failed: {str(e)[:160]}")
        return False

# ---------- Wikimedia Commons (Forgotten Version first choice) ----------
# Public-domain art only — matches the channel's locked visual system.
def wikimedia_image(query, out_path, width=1400):
    try:
        api = "https://commons.wikimedia.org/w/api.php"
        params = {"action": "query", "generator": "search",
                  "gsrsearch": query + " filetype:bitmap",
                  "gsrnamespace": 6, "gsrlimit": 8,
                  "prop": "imageinfo", "iiprop": "url|extmetadata|size",
                  "iiurlwidth": width, "format": "json"}
        r = requests.get(api, params=params, timeout=30,
                         headers={"User-Agent": "MuseQualityBot/1.0 "
                                  "(educational YouTube automation)"})
        pages = r.json().get("query", {}).get("pages", {})
        cands = []
        for p in pages.values():
            ii = (p.get("imageinfo") or [{}])[0]
            lic = ((ii.get("extmetadata") or {}).get("LicenseShortName")
                   or {}).get("value", "")
            if "Public domain" in lic or "CC0" in lic:
                cands.append(ii.get("thumburl") or ii.get("url"))
        for url in cands:
            if not url:
                continue
            if _already_used(url=url):
                log("  Wikimedia: skipped duplicate image.")
                continue
            d = requests.get(url, timeout=40,
                             headers={"User-Agent": "MuseQualityBot/1.0"})
            if d.status_code == 200 and len(d.content) > 20000:
                open(out_path, "wb").write(d.content)
                if _already_used(path=out_path):
                    log("  Wikimedia: skipped duplicate image "
                        "(same bytes, different URL).")
                    continue
                _mark_used(url=url, path=out_path)
                return True
    except Exception as e:
        log(f"  Wikimedia failed: {str(e)[:120]}")
    return False

# Words that carry no visual meaning for a stock search — articles,
# pronouns, common verbs, and the bot's own style-lock words (Pixabay
# has no "3D comic-book illustration" photos, so sending the full
# image_prompt returns random generic photos).
_STOCK_STOPWORDS = set("""
the a an and or of to in at on with you your he she it his her its
is are was were be been being gets get got say says said hand hands
give gives take takes make makes go goes come comes look looks see
sees this that these those there here when then than so as by for
from out up down over under just only very really quite more most
no not now
stylized comic book illustration 3d gta video game style portrait
vertical composition widescreen cinematic realistic photorealistic
""".split())

def stock_keywords(scene, max_n=4):
    """Short stock-friendly keywords for a scene: image_prompt first
    (it describes the visual), narration second. Returns up to max_n
    unique concrete words, in order of appearance."""
    text = (scene.get("image_prompt", "") + " "
            + scene.get("narration", "")).lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    words = []
    for w in text.split():
        if len(w) < 3 or w in _STOCK_STOPWORDS or w in words:
            continue
        if w.endswith("ing") and len(w) > 5:
            continue  # gerunds (pointing, offering, standing) are weak visuals
        words.append(w)
    return words[:max_n]

# ---------- Pixabay stock (fallback for real-world scenes) ----------
def pixabay_image(scene, out_path, vertical=True):
    """Stock fallback. Searches with short concrete keywords (NOT the
    3D-comic image prompt), skips images already used in this run, and
    rejects hits whose tags share no word with the scene keywords."""
    if not PIXABAY_KEY:
        return False
    keywords = stock_keywords(scene)
    queries = []
    if len(keywords) >= 2:
        queries.append(" ".join(keywords))
    if keywords:
        queries.append(keywords[0])
    if not queries:
        return False
    try:
        for q in queries:
            r = requests.get("https://pixabay.com/api/",
                             params={"key": PIXABAY_KEY, "q": q,
                                     "image_type": "photo",
                                     "orientation": "vertical" if vertical
                                     else "horizontal",
                                     "per_page": 10, "safesearch": "true"},
                             timeout=30)
            hits = r.json().get("hits", [])
            for h in hits:
                url = h.get("largeImageURL") or h.get("webformatURL")
                if not url:
                    continue
                if _already_used(url=url):
                    log("  Pixabay: skipped duplicate image.")
                    continue
                # relevance guard: tags must share at least one word
                # with the scene keywords (exact match, or a long
                # keyword contained in a tag word, e.g. america/american)
                if keywords:
                    tags = (h.get("tags") or "").lower()
                    tag_words = set(re.split(r"[^a-z0-9]+", tags))
                    ok = any(tw == kw or (len(kw) >= 5 and kw in tw)
                             for tw in tag_words if tw
                             for kw in keywords)
                    if not ok:
                        log(f"  Pixabay: rejected irrelevant hit "
                            f"(tags: {(h.get('tags') or '')[:60]})")
                        continue
                d = requests.get(url, timeout=40)
                if d.status_code == 200 and len(d.content) > 20000:
                    open(out_path, "wb").write(d.content)
                    if _already_used(path=out_path):
                        log("  Pixabay: skipped duplicate image "
                            "(same bytes, different URL).")
                        continue
                    _mark_used(url=url, path=out_path)
                    return True
            log(f"  Pixabay: no usable hit for query '{q}' — trying next.")
        return False
    except Exception as e:
        log(f"  Pixabay failed: {str(e)[:120]}")
    return False

# ---------- Pollinations (LAST resort only — user rejected it for
# watermark/quality, so it is used only when everything else fails,
# and the run log says so loudly.) ----------
def pollinations_image(prompt, out_path, vertical=True):
    try:
        import urllib.parse
        w, h = (768, 1344) if vertical else (1344, 768)
        for _attempt in range(3):
            url = ("https://image.pollinations.ai/prompt/"
                   + urllib.parse.quote(prompt[:400])
                   + f"?width={w}&height={h}&nologo=true&seed={random.randint(1, 999999)}")
            d = requests.get(url, timeout=120,
                             headers={"User-Agent": "MuseQualityBot/1.0"})
            if (d.status_code == 200
                    and d.headers.get("content-type", "").startswith("image")
                    and len(d.content) > 20000):
                open(out_path, "wb").write(d.content)
                if _already_used(path=out_path):
                    log("  Pollinations: skipped duplicate image, retrying.")
                    continue
                _mark_used(url=url, path=out_path)
                return True
    except Exception as e:
        log(f"  Pollinations failed: {str(e)[:120]}")
    return False

def placeholder_image(out_path, w, h, text=""):
    """Procedural gradient — only so a run never dies for lack of an image."""
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / max(h - 1, 1)
        arr[y, :, 0] = int(18 + 40 * t)
        arr[y, :, 1] = int(16 + 30 * t)
        arr[y, :, 2] = int(34 + 60 * t)
    Image.fromarray(arr).save(out_path, "JPEG", quality=85)
    return out_path

# ---------- per-scene image fetch with fallback chain ----------
def fetch_scene_image(idx, scene, prof, vertical, target_w, target_h):
    if idx == 0:
        # fresh run — clear the dedup sets (a re-run in the same kernel
        # must not treat the new video's images as duplicates)
        _USED_IMAGE_URLS.clear()
        _USED_IMAGE_HASHES.clear()
    raw = f"{IMG_DIR}/raw_{idx:02d}.jpg"
    final = f"{IMG_DIR}/scene_{idx:02d}.jpg"
    prompt = clean_image_prompt(scene.get("image_prompt", ""), prof, vertical)
    shape = "portrait" if vertical else "landscape"
    got, how = False, "none"
    if prof is PROFILES["the-forgotten-version"]:
        # Public-domain art first for mythology.
        q = re.sub(r"[^A-Za-z0-9 ]+", " ",
                   scene.get("image_prompt", ""))[:80]
        if wikimedia_image(q, raw):
            got, how = True, "wikimedia-public-domain"
    if not got and perchance_image(prompt, shape, raw):
        got, how = True, "perchance"
        time.sleep(8)  # be gentle with the free generator
    if not got and pixabay_image(scene, raw, vertical=vertical):
        got, how = True, "pixabay-stock"
    if not got and pollinations_image(prompt, raw, vertical=vertical):
        got, how = True, "pollinations-LAST-RESORT"
    if not got:
        placeholder_image(raw, target_w, target_h)
        how = "placeholder"
        log(f"  Scene {idx}: ALL image sources failed — placeholder used.")
    cover_crop(raw, final, target_w, target_h)
    detail_crop(raw, f"{IMG_DIR}/scene_{idx:02d}_detail.jpg",
                target_w, target_h,
                region=["top", "bottom", "left", "right"][idx % 4])
    log(f"  Scene {idx}: image via {how}")
    return final

# ============================================================
# SFX — procedural, varied, very low volume (~-30dB under voice)
# Never the same whoosh on every cut.
# ============================================================
def _write_wav(path, samples, sr=48000):
    import wave
    samples = np.clip(samples, -0.95, 0.95)
    pcm = (samples * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())

def make_sfx(kind, path, seed=0):
    rng = np.random.default_rng(seed)
    sr = 48000
    if kind == "whoosh":
        n = int(0.35 * sr)
        t = np.arange(n) / sr
        noise = rng.standard_normal(n)
        noise = np.convolve(noise, np.ones(64) / 64, mode="same")
        env = np.sin(np.pi * (t / 0.35)) ** 1.5
        s = noise * env * 0.10
    elif kind == "pop":
        n = int(0.09 * sr)
        t = np.arange(n) / sr
        f = 900 - 600 * (t / 0.09)
        s = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 55) * 0.16
    elif kind == "hit":
        n = int(0.16 * sr)
        t = np.arange(n) / sr
        s = (np.sin(2 * np.pi * 120 * t) * np.exp(-t * 30)
             + rng.standard_normal(n) * np.exp(-t * 90) * 0.4) * 0.18
    else:  # tick
        n = int(0.05 * sr)
        t = np.arange(n) / sr
        s = np.sin(2 * np.pi * 1250 * t) * np.exp(-t * 120) * 0.10
    _write_wav(path, s)
    return path

# ============================================================
# MUSIC BED — procedural soft pad (Am - F - C - G), looped, low.
# Ducked under the voice at mix time (sidechain compression).
# ============================================================
def make_music_bed(path, seconds=72):
    sr = 48000
    chords = [(110.0, 130.81, 164.81, 220.0),   # Am
              (87.31, 130.81, 174.61, 220.0),   # F
              (130.81, 164.81, 196.0, 261.63),  # C
              (98.0, 146.83, 196.0, 246.94)]    # G
    total = int(seconds * sr)
    out = np.zeros(total)
    chord_len = total // 4
    for ci, freqs in enumerate(chords):
        seg = np.zeros(chord_len)
        t = np.arange(chord_len) / sr
        for fi, f in enumerate(freqs):
            det = 1.0 + (0.0015 if fi % 2 else -0.0015)
            seg += (np.sin(2 * np.pi * f * det * t)
                    + 0.4 * np.sin(2 * np.pi * f * 2 * det * t)) / len(freqs)
        attack = np.minimum(1.0, t / 1.5)
        release = np.minimum(1.0, (chord_len / sr - t) / 1.5)
        seg *= attack * release
        out[ci * chord_len:(ci + 1) * chord_len] += seg
    # gentle lowpass (moving average) so it never sounds harsh
    k = np.ones(220) / 220
    out = np.convolve(out, k, mode="same")
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.30
    stereo = np.stack([out, np.roll(out, 240)], axis=1)
    import wave
    pcm = (np.clip(stereo, -0.95, 0.95) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path

# ============================================================
# PART 3 — captions / assembly / thumbnail / upload pack / QC
# ============================================================
import os, json, re, time, math, random, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

ANTON_TTF = os.path.expanduser("~/.fonts/Anton-Regular.ttf")
DEJAVU_TTF = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
DEJAVU_SERIF_TTF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"

def _ass_time(s):
    s = max(0.0, s)
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s % 60
    return f"{h}:{m:02d}:{sec:04.1f}"

def _hex_to_ass(hexcol):
    # #RRGGBB -> ASS &HAABBGGRR
    r, g, b = hexcol[0:2], hexcol[2:4], hexcol[4:6]
    return f"&H00{b}{g}{r}"

def build_ass(words, timings, script, prof, path):
    """Word-by-word karaoke captions (Shorts). Long-form gets NO burned
    captions (locked rule) — only text overlays, built separately."""
    W, H = prof["width"], prof["height"]
    font = prof["caption_font"]
    size = prof["caption_size"]
    prim = _hex_to_ass(prof["caption_primary"])
    sec = _hex_to_ass(prof["caption_secondary"])
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{font},{size},{prim},{sec},&H00000000,&H00000000,"
        f"1,0,0,0,100,100,0,0,1,{prof['caption_outline']},0,"
        f"{prof['caption_align']},20,20,{prof['caption_margin_v']},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
    ]
    # group words into lines by scene, max 8 words per line
    idx = 0
    for si, sc in enumerate(script["scenes"]):
        n = len(sc.get("narration", "").split())
        ws = words[idx:idx + n]
        idx += n
        if not ws:
            # fallback: no word timings for this scene — plain line event
            # covering the scene, so captions never silently vanish.
            s, e = timings[si]
            nar = sc.get("narration", "")
            for lo in range(0, max(1, len(nar.split())), 8):
                chunk_txt = " ".join(nar.split()[lo:lo + 8])
                lines.append(
                    f"Dialogue: 0,{_ass_time(s + 0.25)},"
                    f"{_ass_time(e + 0.25)},Cap,,0,0,0,,{chunk_txt}")
            continue
        for lo in range(0, len(ws), 8):
            chunk = ws[lo:lo + 8]
            start = chunk[0]["start"] + 0.25   # +0.25s lead-in offset
            end = chunk[-1]["end"] + 0.25 + 0.12
            parts = []
            for w in chunk:
                dur_cs = max(8, int(round((w["end"] - w["start"]) * 100)))
                txt = w["text"].replace("{", "").replace("}", "")
                # NOTE: trailing space after each word — without it the
                # karaoke words render jammed together with no gaps.
                parts.append(f"{{\\k{dur_cs}}}{txt} ")
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},"
                         f"Cap,,0,0,0,,{''.join(parts)}")
    open(path, "w").write("\n".join(lines))
    return path

def build_overlays_ass(script, timings, prof, path):
    """Forgotten Version: NO burned captions — only 2-3 text overlays
    (dates / sources) from the script, gold serif, upper area."""
    W, H = prof["width"], prof["height"]
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Ov,DejaVu Serif,64,&H0027A2C9,&H00FFFFFF,&H00000000,"
        f"&HAA000000,1,0,0,0,100,100,0,0,1,4,0,8,40,40,150,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
    ]
    shown = 0
    for si, sc in enumerate(script["scenes"]):
        ov = (sc.get("overlay") or "").strip()
        if not ov or shown >= 3:
            continue
        s, e = timings[si]
        lines.append(f"Dialogue: 0,{_ass_time(s + 0.25 + 0.3)},"
                     f"{_ass_time(min(e + 0.25, s + 0.25 + 4.0))},Ov,,0,0,0,,"
                     f"{ov}")
        shown += 1
    open(path, "w").write("\n".join(lines))
    return path

# ============================================================
# SHOT PLANNING
# Shorts: cut every ~2.2s (never slower than 2.5s). Forgotten Version:
# NO fixed timer — a shot lasts as long as its narration needs
# (variable, story-driven); split only if one scene runs >12s.
# Every shot gets DIFFERENT motion than the shot before it
# (never repetitive zooming) and a different transition.
# ============================================================
MOTIONS_SHORTS = ["zin", "zout", "panl", "panr", "hold"]
MOTIONS_FV = ["zin", "zout", "panl"]          # slow, calm
TRANS_CYCLE = ["fade", "slide", "whip", "fade", "slide"]
XFADE = {"fade": ("fade", 0.40), "slide": ("slideleft", 0.40),
         "whip": ("wipeleft", 0.25), "impact": ("fade", 0.08),
         "push": ("fade", 0.30), "pull": ("fade", 0.30)}
SFX_CYCLE = ["whoosh", "pop", "tick", "hit"]

def plan_shots(script, words, timings, prof):
    shots = []
    pace = prof.get("pace_s") or 0
    motions = MOTIONS_FV if prof["kind"] == "longform" else MOTIONS_SHORTS
    mi = 0
    last_motion = None
    last_trans = None
    widx = 0
    for si, sc in enumerate(script["scenes"]):
        n = len(sc.get("narration", "").split())
        ws = words[widx:widx + n]
        widx += n
        s0, e0 = timings[si]
        s0 += 0.25  # lead-in offset -> output time
        e0 += 0.25
        if not ws:
            continue
        if prof["kind"] == "shorts":
            # split scene into <=pace chunks by word timing
            chunk, cstart = [], ws[0]["start"] + 0.25
            for w in ws:
                chunk.append(w)
                if (w["end"] + 0.25) - cstart >= pace and len(chunk) >= 2:
                    shots.append(_mk_shot(si, sc, cstart,
                                          w["end"] + 0.25, motions,
                                          mi, last_motion, last_trans))
                    mi += 1
                    last_motion = shots[-1]["motion"]
                    last_trans = shots[-1]["transition"]
                    chunk, cstart = [], w["end"] + 0.25
            if chunk:
                shots.append(_mk_shot(si, sc, cstart,
                                      chunk[-1]["end"] + 0.25, motions,
                                      mi, last_motion, last_trans))
                mi += 1
                last_motion = shots[-1]["motion"]
                last_trans = shots[-1]["transition"]
        else:
            # long-form: one shot per scene, split only if > max_shot_s
            dur = e0 - s0
            if dur > prof["max_shot_s"]:
                mid = s0 + dur / 2
                for (a, b, det) in [(s0, mid, False), (mid, e0, True)]:
                    shots.append(_mk_shot(si, sc, a, b, motions, mi,
                                          last_motion, last_trans,
                                          detail=det))
                    mi += 1
                    last_motion = shots[-1]["motion"]
                    last_trans = shots[-1]["transition"]
            else:
                shots.append(_mk_shot(si, sc, s0, e0, motions, mi,
                                      last_motion, last_trans))
                mi += 1
                last_motion = shots[-1]["motion"]
                last_trans = shots[-1]["transition"]
    # drop degenerate shots, enforce min duration on long-form
    out = []
    for sh in shots:
        if sh["dur"] < 0.5:
            continue
        if prof["kind"] == "longform" and sh["dur"] < prof["min_shot_s"]:
            if out:
                out[-1]["dur"] += sh["dur"]
                out[-1]["end"] = sh["end"]
                continue
        out.append(sh)
    return out

def _mk_shot(si, sc, start, end, motions, mi, last_motion, last_trans,
             detail=False):
    motion = motions[mi % len(motions)]
    if motion == last_motion:
        motion = motions[(mi + 1) % len(motions)]
    tr = (sc.get("transition") or "").lower()
    if tr not in XFADE:
        tr = TRANS_CYCLE[mi % len(TRANS_CYCLE)]
    if tr == last_trans:
        tr = TRANS_CYCLE[(mi + 1) % len(TRANS_CYCLE)]
    sfx = (sc.get("sfx") or "").lower()
    if sfx not in ("whoosh", "pop", "hit", "tick"):
        sfx = SFX_CYCLE[mi % len(SFX_CYCLE)]
    return {"scene": si, "start": start, "end": end,
            "dur": max(0.5, end - start), "motion": motion,
            "transition": tr, "sfx": sfx, "detail": detail}

# ============================================================
# SHOT RENDERING — Ken Burns via zoompan (varied per shot)
# ============================================================
def render_shot(img, motion, dur, w, h, fps, out_path, slow=False,
                anim_clip=None):
    if anim_clip and os.path.exists(anim_clip):
        # Real AI motion: loop the 2s AnimateDiff clip to fill the shot.
        # Scale + cover-crop to the exact frame size (the clip is already
        # the right aspect ratio; this is only a safety net).
        run(f'ffmpeg -y -v error -stream_loop -1 -i "{anim_clip}" '
            f'-vf "scale={w}:{h}:force_original_aspect_ratio=increase,'
            f'crop={w}:{h}" -t {dur:.3f} -r {fps} -c:v libx264 '
            f'-pix_fmt yuv420p "{out_path}"')
        return out_path
    frames = max(2, int(round(dur * fps)))
    # Strong, clearly visible Ken Burns on a phone: 28% zoom for Shorts,
    # 8% for slow long-form. (12% was too subtle to notice — the video
    # felt like a slideshow.) Pans use the same z as their zoom base,
    # so they travel further too. "hold" keeps its tiny 0.02 drift.
    z = 0.08 if slow else 0.28
    if motion == "zin":
        zs, xs, ys = f"1.0+{z}*on/{frames}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "zout":
        zs, xs, ys = f"{1 + z}-{z}*on/{frames}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "panl":
        zs, xs, ys = f"{1 + z}", f"(iw-iw/zoom)*on/{frames}", "ih/2-(ih/zoom/2)"
    elif motion == "panr":
        zs, xs, ys = f"{1 + z}", f"(iw-iw/zoom)*(1-on/{frames})", "ih/2-(ih/zoom/2)"
    else:  # hold — almost still, tiny drift (deadpan hold where the joke needs it)
        zs, xs, ys = f"1.0+0.02*on/{frames}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    vf = (f"zoompan=z='{zs}':x='{xs}':y='{ys}':d={frames}:"
          f"s={w}x{h}:fps={fps}")
    run(f'ffmpeg -y -v error -loop 1 -i "{img}" -vf "{vf}" '
        f'-frames:v {frames} -c:v libx264 -pix_fmt yuv420p "{out_path}"')
    return out_path

def concat_xfade(shot_files, transitions, durations, out_path):
    inputs = "".join(f'-i "{f}" ' for f in shot_files)
    filt = ""
    last = "[0:v]"
    offset = durations[0]
    for i in range(1, len(shot_files)):
        ttype, tdur = XFADE.get(transitions[i - 1], ("fade", 0.40))
        filt += (f"{last}[{i}:v]xfade=transition={ttype}:duration={tdur}:"
                 f"offset={offset - tdur:.3f}[x{i}];")
        last = f"[x{i}]"
        offset = offset + durations[i] - tdur
    filt = filt.rstrip(";")
    run(f'ffmpeg -y -v error {inputs} -filter_complex "{filt}" '
        f'-map "{last}" -t {offset:.3f} -c:v libx264 -pix_fmt yuv420p '
        f'"{out_path}"')
    return out_path

# ============================================================
# AI 2D ANIMATION — AnimateDiff (FREE, open-source, Apache 2.0)
# Turns a scene's still image into a short animated clip (16 frames
# at 8 fps = 2s, looped to fill the shot). The scene image is passed
# as the IP-Adapter reference, so the character/scene stays the same
# and only subtle, natural motion is added (NOT chaotic morphing).
#
# RULES: (1) Animation is a BONUS, never a dependency — if anything
# fails (no GPU, deps missing, OOM, download error) the bot logs it
# and falls back to the Ken Burns stills path for that scene (or all
# scenes). The run NEVER dies because animation failed.
# (2) Bounded: at most 3 scenes for Shorts (hook + first 2), 1 scene
# (hook) for long-form, plus a 10-minute total time budget. Each clip
# is ~60-150s on a Colab T4, so 3 clips add ~3-8 min per Short.
# (3) No API key, no payment, no sign-up — models download once from
# Hugging Face (~5GB) and are cached for the session.
# ============================================================
ANIM_FRAMES = 16
ANIM_FPS = 8
ANIM_STEPS = 25
ANIM_GUIDANCE = 7.5
ANIM_IP_SCALE = 0.6
ANIM_MAX_SCENES_SHORTS = 3
ANIM_MAX_SCENES_LONGFORM = 1
ANIM_TIME_BUDGET_S = 600      # stop starting new clips after 10 min
ANIM_SLOW_CLIP_S = 240        # if one clip takes longer, stop animating
ANIM_BASE_MODEL = "runwayml/stable-diffusion-v1-5"
ANIM_MOTION_ADAPTER = "guoyww/animatediff-motion-adapter-v1-5-2"
ANIM_IP_ADAPTER_REPO = "h94/IP-Adapter"
ANIM_IP_ADAPTER_SUBFOLDER = "models"
ANIM_IP_ADAPTER_WEIGHT = "ip-adapter_sd15.bin"


def _anim_available():
    """True only when a CUDA GPU is present (Colab T4 has one)."""
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def _load_anim_pipe(cpu_offload):
    """Load SD 1.5 + AnimateDiff motion adapter + IP-Adapter.
    Models download once from Hugging Face (~5GB) and are cached.
    cpu_offload=True is the memory-safe path (slower, but fits any GPU)."""
    import torch
    from diffusers import AnimateDiffPipeline, MotionAdapter, DDIMScheduler
    adapter = MotionAdapter.from_pretrained(
        ANIM_MOTION_ADAPTER, torch_dtype=torch.float16)
    pipe = AnimateDiffPipeline.from_pretrained(
        ANIM_BASE_MODEL, motion_adapter=adapter,
        torch_dtype=torch.float16)
    pipe.scheduler = DDIMScheduler.from_pretrained(
        ANIM_BASE_MODEL, subfolder="scheduler")
    pipe.enable_vae_slicing()
    if cpu_offload:
        pipe.enable_attention_slicing()
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
    pipe.load_ip_adapter(ANIM_IP_ADAPTER_REPO,
                         subfolder=ANIM_IP_ADAPTER_SUBFOLDER,
                         weight_name=ANIM_IP_ADAPTER_WEIGHT)
    pipe.set_ip_adapter_scale(ANIM_IP_SCALE)
    return pipe


def _frames_to_mp4(frames, out_path, fps=8):
    """Write PIL frames to a small MP4 with ffmpeg (no extra deps)."""
    tmp = out_path + ".frames"
    os.makedirs(tmp, exist_ok=True)
    for i, fr in enumerate(frames):
        fr.save(f"{tmp}/f{i:03d}.png")
    run(f'ffmpeg -y -v error -framerate {fps} -i "{tmp}/f%03d.png" '
        f'-c:v libx264 -pix_fmt yuv420p -movflags +faststart "{out_path}"')
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return out_path


def animate_scenes(script, img_files, prof, vertical, W, H):
    """Animate the hook + first key scenes with AnimateDiff.
    Returns {scene_idx: clip_mp4_path}. Any scene not in the dict uses
    the Ken Burns stills path. Never raises — failures fall back."""
    clips = {}
    if not img_files:
        return clips
    if not _anim_available():
        log("AnimateDiff: no CUDA GPU found — using Ken Burns stills.")
        return clips
    try:
        import torch
    except Exception as e:
        log(f"AnimateDiff: torch missing ({e}) — using Ken Burns stills.")
        return clips
    n_anim = (ANIM_MAX_SCENES_SHORTS if prof["kind"] == "shorts"
              else ANIM_MAX_SCENES_LONGFORM)
    targets = list(range(min(n_anim, len(img_files))))
    if not targets:
        return clips
    log(f"AnimateDiff: animating {len(targets)} scene(s) "
        f"(hook + first key scenes) — rest use Ken Burns stills...")
    pipe = None
    try:
        pipe = _load_anim_pipe(cpu_offload=False)
        log("AnimateDiff: pipeline loaded on GPU.")
    except Exception as e:
        log(f"AnimateDiff: GPU load failed ({str(e)[:140]}) — "
            f"retrying with CPU offload...")
        try:
            pipe = _load_anim_pipe(cpu_offload=True)
            log("AnimateDiff: pipeline loaded with CPU offload.")
        except Exception as e2:
            log(f"AnimateDiff: load failed ({str(e2)[:140]}) — "
                f"using Ken Burns stills for all scenes.")
            return clips
    anim_dir = OUT + "/anim"
    os.makedirs(anim_dir, exist_ok=True)
    aw, ah = (512, 896) if vertical else (896, 512)
    t_start = time.time()
    import gc
    for si in targets:
        if time.time() - t_start > ANIM_TIME_BUDGET_S:
            log("AnimateDiff: time budget reached — remaining scenes "
                "use Ken Burns stills.")
            break
        scene = script["scenes"][si]
        t_clip = time.time()
        try:
            ref = Image.open(img_files[si]).convert("RGB")
            prompt = clean_image_prompt(
                scene.get("image_prompt", ""), prof, vertical)[:300]
            gen = torch.Generator(device="cuda").manual_seed(42 + si)
            out = pipe(prompt=prompt,
                       negative_prompt=prof["image_negative"],
                       ip_adapter_image=ref,
                       num_frames=ANIM_FRAMES,
                       guidance_scale=ANIM_GUIDANCE,
                       num_inference_steps=ANIM_STEPS,
                       width=aw, height=ah, generator=gen)
            clip = f"{anim_dir}/scene_{si:02d}.mp4"
            _frames_to_mp4(out.frames[0], clip, fps=ANIM_FPS)
            clips[si] = clip
            took = time.time() - t_clip
            log(f"  Scene {si}: animated clip OK ({ANIM_FRAMES} frames, "
                f"{took:.0f}s)")
            if took > ANIM_SLOW_CLIP_S:
                log("AnimateDiff: clip was slow — stopping animation "
                    "here, rest use Ken Burns stills.")
                break
        except torch.cuda.OutOfMemoryError:
            log(f"  Scene {si}: AnimateDiff ran out of GPU memory — "
                "remaining scenes use Ken Burns stills.")
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
            break
        except Exception as e:
            log(f"  Scene {si}: animation failed ({str(e)[:140]}) — "
                "Ken Burns for this scene.")
            continue
        finally:
            gc.collect()
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
    if clips:
        log(f"AnimateDiff DONE: {len(clips)}/{len(targets)} scene(s) "
            f"animated, rest use Ken Burns stills.")
    else:
        log("AnimateDiff: no clips produced — all scenes use Ken Burns.")
    return clips

# ============================================================
# AUDIO MIX — ducked music + SFX on exact cuts
# ============================================================
def mix_audio(voice_wav, music_wav, sfx_events, total_dur, out_path):
    # sfx_events: list of (wav_path, time_s) in OUTPUT time
    inputs = f'-i "{voice_wav}" -stream_loop -1 -i "{music_wav}"'
    for p, _ in sfx_events:
        inputs += f' -i "{p}"'
    filt = ("[1:a]volume=0.10[m];"
            "[m][0:a]sidechaincompress=threshold=0.03:ratio=6:attack=100:"
            "release=600[duck];")
    amix_in = "[0:a][duck]"
    for i, (p, t) in enumerate(sfx_events):
        ms = int(round(t * 1000))
        filt += f"[{2 + i}:a]adelay={ms}|{ms},volume=0.5[s{i}];"
        amix_in += f"[s{i}]"
    n = 2 + len(sfx_events)
    filt += f"{amix_in}amix=inputs={n}:normalize=0[aout]"
    run(f'ffmpeg -y -v error {inputs} -filter_complex "{filt}" '
        f'-map "[aout]" -t {total_dur:.3f} -c:a aac -b:a 160k "{out_path}"')
    return out_path

# ============================================================
# THUMBNAIL + UPLOAD PACK
# ============================================================
def make_thumbnail(hook_img, text, prof, out_path):
    im = Image.open(hook_img).convert("RGB")
    iw, ih = im.size
    tw, th = 1280, 720
    scale = max(tw / iw, th / ih)
    im = im.resize((int(iw * scale + 0.5), int(ih * scale + 0.5)),
                   Image.LANCZOS)
    x, y = (im.width - tw) // 2, (im.height - th) // 2
    im = im.crop((x, y, x + tw, y + th))
    # dark bottom gradient so text reads
    grad = Image.new("L", (1, th))
    grad.putdata([int(255 * (yy / th) ** 2 * 0.55) for yy in range(th)])
    grad = grad.resize((tw, th))
    black = Image.new("RGB", (tw, th), (0, 0, 0))
    im = Image.composite(black, im, grad)
    d = ImageDraw.Draw(im)
    font_path = ANTON_TTF if os.path.exists(ANTON_TTF) else DEJAVU_TTF
    words = text.split()
    lines, cur = [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        f = ImageFont.truetype(font_path, 120)
        if d.textlength(t, font=f) > tw - 120 and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    if cur:
        lines.append(cur)
    fs = 120 if len(lines) == 1 else 100
    f = ImageFont.truetype(font_path, fs)
    total_h = len(lines) * int(fs * 1.15)
    y0 = (th - total_h) // 2
    gold = tuple(int(prof["thumb_text_color"][i:i + 2], 16)
                 for i in (0, 2, 4))
    for li, ln in enumerate(lines):
        twd = d.textlength(ln, font=f)
        d.text(((tw - twd) / 2, y0 + li * int(fs * 1.15)), ln, font=f,
               fill=gold, stroke_width=6, stroke_fill=(0, 0, 0))
    im.save(out_path, "JPEG", quality=90)
    return out_path

def et_to_ist(et_hhmm):
    h, m = map(int, et_hhmm.split(":"))
    total = h * 60 + m + 630  # EST (UTC-5) -> IST (UTC+5:30) = +10h30m
    d = "same day" if total < 1440 else "next day"
    total %= 1440
    return f"{total // 60:02d}:{total % 60:02d} IST ({d})"

def write_upload_pack(script, prof, video_path, thumb_path, out_path):
    tags = ", ".join(script.get("hashtags", []))
    desc = (script.get("description", "") + "\n\n"
            + script.get("debate_question", "") + "\n"
            + script.get("tease", "") + "\n\n"
            + " ".join(script.get("hashtags", [])) + "\n\n"
            + "Visuals: AI-generated illustrations, animated with motion. "
              "Music: original procedural ambient bed (no attribution needed).")
    pack = (
        f"TITLE: {script.get('title','')}\n\n"
        f"DESCRIPTION:\n{desc}\n\n"
        f"HASHTAGS: {tags}\n\n"
        f"CATEGORY: {prof['category']}\n"
        f"LANGUAGE: English\n"
        f"LICENCE: Standard YouTube licence\n"
        f"AUDIENCE: Not made for kids\n"
        f"COMMENTS: On\n\n"
        f"BEST PUBLISH TIME: {prof['publish_et']} ET "
        f"= {et_to_ist(prof['publish_et'])}\n\n"
        f"VIDEO FILE: {video_path}\n"
        f"THUMBNAIL: {thumb_path}\n"
    )
    open(out_path, "w").write(pack)
    return pack

# ============================================================
# QC + MAIN RUN
# ============================================================
def qc_checks(mp4, expected_dur, thumb, pack):
    ok = True
    def check(name, cond, detail=""):
        nonlocal ok
        print(f"  [{'PASS' if cond else 'FAIL'}] {name} {detail}")
        ok = ok and bool(cond)
    print("\n--- QC ---")
    check("file exists", os.path.exists(mp4),
          f"({os.path.getsize(mp4) // 1024 // 1024} MB)" if os.path.exists(mp4) else "")
    dur = ffprobe_duration(mp4) if os.path.exists(mp4) else 0
    check("duration", abs(dur - expected_dur) < 2.0,
          f"({dur:.1f}s vs expected {expected_dur:.1f}s)")
    r = run(f'ffprobe -v error -show_entries stream=codec_type '
            f'-of csv=p=0 "{mp4}"', check=False)
    streams = r.stdout.strip().split("\n") if r.stdout else []
    check("video stream", "video" in streams)
    check("audio stream", "audio" in streams)
    # black frames?
    r = run(f'ffmpeg -v info -i "{mp4}" -vf '
            f'"blackdetect=d=0.5:pic_th=0.98:pix_th=0.10" -f null -',
            check=False)
    blacks = len(re.findall(r"black_start", r.stderr))
    check("no long black segments", blacks == 0, f"({blacks} found)")
    # frozen frames? sample 3 frames, compare brightness variance
    frozen = False
    try:
        import subprocess as sp
        vals = []
        for frac in (0.25, 0.5, 0.75):
            t = dur * frac
            p = f"{OUT}/qc_{int(frac*100)}.jpg"
            run(f'ffmpeg -y -v error -ss {t:.1f} -i "{mp4}" '
                f'-frames:v 1 "{p}"', check=False)
            im = np.asarray(Image.open(p).convert("L"), dtype=float)
            vals.append(float(im.mean()))
        frozen = max(vals) - min(vals) < 0.5
    except Exception:
        pass
    check("not frozen (frames differ)", not frozen, f"(means {vals})")
    check("thumbnail exists", os.path.exists(thumb))
    check("upload pack exists", os.path.exists(pack))
    print(f"QC RESULT: {'ALL PASS' if ok else 'ISSUES FOUND — review before uploading'}")
    return ok

def run_bot():
    prof = PROFILE
    vertical = prof["height"] > prof["width"]
    W, H, FPS = prof["width"], prof["height"], prof["fps"]
    log(f"=== BUILDING: {prof['display']} | {TOPIC} | "
        f"{'SHORTS' if vertical else 'LONG-FORM'} {W}x{H} ===")
    # ---- images: one fresh image per scene (never reused) ----
    log("PART 2: fetching one fresh image per scene...")
    img_files = []
    for i, sc in enumerate(SCRIPT["scenes"]):
        img_files.append(fetch_scene_image(i, sc, prof, vertical, W, H))
    log(f"PART 2 DONE: {len(img_files)} images.")
    # ---- AI 2D animation (AnimateDiff): hook + first key scenes.
    # Falls back to Ken Burns stills per scene if anything fails —
    # the run never stops because animation failed. ----
    anim_clips = animate_scenes(SCRIPT, img_files, prof, vertical, W, H)
    # ---- SFX + music ----
    sfx_dir = OUT + "/audio/sfx"
    os.makedirs(sfx_dir, exist_ok=True)
    sfx_paths = {}
    for k in ("whoosh", "pop", "hit", "tick"):
        sfx_paths[k] = make_sfx(k, f"{sfx_dir}/{k}.wav",
                                seed=hash(k) % 1000)
    music_path = make_music_bed(OUT + "/audio/music.wav", seconds=72)
    # ---- shot plan ----
    shots = plan_shots(SCRIPT, WORDS, TIMINGS, prof)
    log(f"Planned {len(shots)} shots "
        f"(pace {prof.get('pace_s') or 'variable/story-driven'}s).")
    # ---- render shots ----
    slow = prof["kind"] == "longform"
    shot_files = []
    for i, sh in enumerate(shots):
        base = img_files[sh["scene"]]
        img = (f"{IMG_DIR}/scene_{sh['scene']:02d}_detail.jpg"
               if sh.get("detail") else base)
        fp = f"{OUT}/shots/shot_{i:03d}.mp4"
        # Animated clip for this scene if AnimateDiff produced one
        # (detail shots keep Ken Burns on the detail crop).
        anim = None if sh.get("detail") else anim_clips.get(sh["scene"])
        render_shot(img, sh["motion"], sh["dur"], W, H, FPS, fp, slow=slow,
                    anim_clip=anim)
        shot_files.append(fp)
        if i % 5 == 0:
            log(f"  rendered shot {i+1}/{len(shots)}")
    # ---- concat with varied transitions ----
    trans = [sh["transition"] for sh in shots[1:]]
    durs = [sh["dur"] for sh in shots]
    silent_v = OUT + "/silent.mp4"
    concat_xfade(shot_files, trans, durs, silent_v)
    total_dur = ffprobe_duration(silent_v)
    log(f"Video track: {total_dur:.1f}s")
    # ---- captions (Shorts) or overlays only (Forgotten Version long-form) ----
    ass_path = None
    if prof["kind"] == "shorts":
        ass_path = OUT + "/caps.ass"
        build_ass(WORDS, TIMINGS, SCRIPT, prof, ass_path)
        log("Captions: word-by-word karaoke ASS built.")
    else:
        ass_path = OUT + "/overlays.ass"
        build_overlays_ass(SCRIPT, TIMINGS, prof, ass_path)
        log("Overlays: 2-3 text overlays built (no burned captions).")
    # ---- audio mix: voice + ducked music + SFX on exact cuts ----
    sfx_events = []
    for i, sh in enumerate(shots):
        sfx_events.append((sfx_paths[sh["sfx"]], sh["start"]))
    # hook gets a low hit under the first line
    sfx_events.append((sfx_paths["hit"], 0.25))
    audio_mix = OUT + "/audio/final_mix.m4a"
    mix_audio(OUT + "/audio/voice_proc.wav", music_path,
              sfx_events, total_dur, audio_mix)
    log("Audio mixed: voice + ducked music + SFX on cuts.")
    # ---- final mux: watermark + captions ----
    slug = re.sub(r"[^a-z0-9]+", "-", TOPIC.lower()).strip("-")[:50]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    final_dir = "/content/output"
    os.makedirs(final_dir, exist_ok=True)
    final_mp4 = f"{final_dir}/{slug}-{stamp}.mp4"
    vf_parts = []
    wm = WATERMARK or prof.get("watermark_default", "")
    if wm:
        fontfile = ANTON_TTF if os.path.exists(ANTON_TTF) else DEJAVU_TTF
        fs = 64 if vertical else 44
        vf_parts.append(
            f"drawtext=fontfile={fontfile}:text='{wm}':fontsize={fs}:"
            f"fontcolor=white@0.35:x=(w-text_w)/2:y=(h-text_h)/2")
    if ass_path:
        vf_parts.append(f"subtitles='{ass_path}'")
    vf = ",".join(vf_parts)
    cmd = (f'ffmpeg -y -v error -i "{silent_v}" -i "{audio_mix}" '
           + (f'-vf "{vf}" ' if vf else "")
           + f'-map 0:v -map 1:a -c:v libx264 -crf 20 -preset medium '
           f'-c:a copy -movflags +faststart -shortest "{final_mp4}"')
    run(cmd)
    # ---- thumbnail + upload pack ----
    thumb = f"{final_dir}/{slug}-{stamp}-thumb.jpg"
    make_thumbnail(img_files[0], SCRIPT.get("thumbnail_text", TOPIC),
                   prof, thumb)
    pack_path = f"{final_dir}/{slug}-{stamp}-upload-pack.txt"
    pack = write_upload_pack(SCRIPT, prof, final_mp4, thumb, pack_path)
    # ---- QC ----
    expected = PROC_DUR
    qc_ok = qc_checks(final_mp4, expected, thumb, pack_path)
    print("\n================ UPLOAD PACK ================\n" + pack)
    print(f"\nVIDEO:  {final_mp4}")
    print(f"THUMB:  {thumb}")
    print(f"PACK:   {pack_path}")
    print(f"QC:     {'PASS' if qc_ok else 'REVIEW NEEDED'}")
    print("=============================================")
    return {"video": final_mp4, "thumb": thumb, "pack": pack_path,
            "qc_ok": qc_ok}

RESULT = run_bot()
