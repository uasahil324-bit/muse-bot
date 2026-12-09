# ============================================================
# MUSE-QUALITY BOT  |  PART 1
# Channel profiles + Groq script + Edge TTS voiceover
# Run this cell after the CONFIG cell. It defines everything
# and then generates the script + voiceover for the run.
# ============================================================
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

# LONG-FORM MODE — one long-form per channel per day, SAME channels,
# no new account (user, 2026-12-08: "inme hi long form bhi start
# krte h"). A run is long-form when the LONG_FORM env var is "1" OR
# DURATION_S >= 180. First-test cap: LONG_FORM_MAX_S = 600 (10 min)
# for every long-form channel — Loss Leader wants 10-15 min
# eventually, but 12-15 min only after the first 10-min test proves
# the GitHub CPU runtime fits the 90-min job timeout.
LONG_FORM_MAX_S = 600
# DURATION CEILING (Dec 9, run 48347996514): a 30s request shipped a
# 37.5s video. The script word cap and the voice fit below both use
# these numbers, so the rendered Short can never exceed 120% of the
# request (36s for a 30s Short) — and normally lands ON the request.
SHORTS_MAX_WORDS_PER_SEC = 2.9   # hard script ceiling (was 3.2)
SHORTS_LOOP_TAIL_S = 0.45        # seamless loop-back shot after voice
VOICE_LEAD_IN_S = 0.25           # silence before the first word
VOICE_FIT_MARGIN_S = 0.20        # safety margin inside the ceiling
VOICE_MAX_ATEMPO = 1.75          # never chipmunk a voice to fit
# HOOK FORMULA (user direction, 2026-12-08 — applies to EVERY script,
# Shorts AND long-form): the hook is DIRECT (sidha, no warmup), a
# STRONG statement, BREAKING/shocking, and something that sounds VERY
# STRANGE/WEIRD to hear ("sunne me boht ajeeb lage"). The viewer must
# stop and think "what?!". Examples: "MY STEPMOM CHECKED INTO A
# LUXURY HOTEL... SO I CHECKED INTO THE ROOM ACROSS THE HALLWAY" /
# "MY FIANCE TRIED TO FLEE THE COUNTRY WITH MY TRUST FUND..." / "MY
# ENTIRE FAMILY WAS ARRESTED AT 3 AM...". NO introduction, NO title
# card before the hook — the video starts directly with the hook line.
HOOK_FORMULA = (
    "HOOK FORMULA (never break it): the hook is DIRECT (no warmup, "
    "no introduction, no title card — the video starts directly "
    "with the hook line), a STRONG statement, BREAKING/shocking, and "
    "something that sounds VERY STRANGE/WEIRD to hear — the viewer "
    "must stop and think 'what?!'. Like: 'MY STEPMOM CHECKED INTO A "
    "LUXURY HOTEL... SO I CHECKED INTO THE ROOM ACROSS THE HALLWAY' "
    "or 'MY FIANCE TRIED TO FLEE THE COUNTRY WITH MY TRUST FUND...'. "
    "The first line IS the most absurd/shocking moment of the story. "
    "TIGHT MIDDLE, NO WEAK POINT (applies to EVERY channel, EVERY "
    "script): the script must keep the viewer PULLED IN through the "
    "MIDDLE too — never loose, never slack, never a dull stretch "
    "anywhere. Every scene must earn its place; if a scene does not "
    "tighten the grip, cut it or rewrite it. The audience must find "
    "NO weak point in any script on any channel. ONLY HIGH NOTES AND "
    "HOOKS (user, Dec 9 — 'script tight, low points nhi, sirf high "
    "notes hooks'): EVERY scene must be a HIGH NOTE (a punch, a twist, "
    "a reveal, a joke, a shock, a strong emotion) or a HOOK (an open "
    "loop, a question, a tease that makes the viewer NEED the next "
    "scene). NO LOW POINTS — no filler scenes, no setup scenes, no "
    "'and then' narration, no calm explainy stretches, no breathing "
    "room that is not itself a hook. If a scene is neither a high "
    "note nor a hook, CUT it. The script is TIGHT: every line either "
    "hits hard or pulls the viewer forward, nothing in between. "
    "EMOTION + HIGH STAKES (user, Dec 9): every scene shows a CLEAR "
    "EMOTION (embarrassment, panic, thrill, rage, disbelief — the "
    "character FEELS it) and RAISES THE STAKES (what is at risk, why it "
    "matters, what happens if it goes wrong). The voiceover must sound "
    "like the character is LIVING it — never flat, never monotonous, "
    "never a zero-effort dump. Embarrassing moments must feel "
    "genuinely embarrassing; the audience must feel the cringe. "
    "VISUAL HOOK ON MUTE "
    "(applies to EVERY channel, EVERY script): the FIRST VISUAL must "
    "also be the most absurd/shocking moment — the visual ALONE must "
    "hook the viewer even on MUTE. First frame = the most impossible "
    "thing in the story (not a setup, not a wide establishing shot). "
    "The visual + the hook text together must tell the story in 1 "
    "second. The first shot must have MOTION (mist, flashlight beam, "
    "water, movement — never a frozen still). One bright element on a "
    "dark frame (flashlight, gold text, glowing eyes) creates instant "
    "focus. The viewer must think 'what IS that?!' in 1 second — "
    "something they cannot identify instantly. Faces and eyes stop "
    "the scroll."
)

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
    "seamless_loop": True,         # loop-back: first image returns
                                   # for 0.45s so the Short restarts
                                   # with no visible cut
    "width": 1080, "height": 1920, "fps": 30,
    "pace_s": 1.8,                 # fast: every scene is cut into
                                   # 1-2 shots (hard 2.6s shot ceiling;
                                   # a very long scene adds a 3rd cut)
                                   # so the visual never lingers
    "n_scenes": 10,                # 10 short scenes (was 7): more
                                   # distinct images + faster cutting
    "voice": "en-US-ChristopherNeural",
    "rate_pct": 18,
    "kokoro_speed": 1.15,  # FAST fun energy (MAI_03-style pace)
    "deepgram_voice": "aura-2-zeus-en",  # Deepgram Aura-2: powerful,
    # commanding male voice — fits Doom/superhero, natural + emotional
    # (user, Dec 9: best audio, natural, human touch, emotion)
    "hook_pitch": "+12%",
    "caption_font": "Anton",
    "caption_size": 96,
    "caption_primary": "FFFFFF",   # spoken word -> white
    "caption_secondary": "FFD21F", # upcoming word -> yellow
    "caption_outline": 8,
    "caption_align": 8,            # top-center (upper area, never bottom 20%)
    "caption_margin_v": 220,
    "watermark_default": "",
    "image_style": ("GTA 5-style 3D comic cartoon, cel-shaded video game "
                    "cutscene, bold black outlines, flat vibrant colors, "
                    "comic book illustration, NOT photorealistic, NOT a "
                    "photograph, NOT realistic — cartoon 3D render only, "
                    "expressive, high detail"),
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
        "fast punchy lines, punch last in its line. 7) Doctor Doom ALWAYS "
        "wears his GREEN HOOD and GREEN CLOAK over silver armour, with an "
        "angular gunmetal-silver steel faceplate (riveted, menacing, "
        "metallic shine) and glowing green eyes in narrow slits — put "
        "'green hood and green cloak' in EVERY Doom image prompt. NEVER "
        "describe facial expressions — head angle, eye slits, posture and "
        "gestures only. No mouth, no teeth, no lips, never a white face, "
        "never smooth skin. 8) Visual jokes: setup and payoff are separate "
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
    "seamless_loop": True,         # 0.45s loop-back on the first image
    "width": 1080, "height": 1920, "fps": 30,
    "pace_s": 1.7,                 # FAST + snappy: 1-2 shots per
                                   # scene (hard 2.6s ceiling, wide
                                   # first + at most one detail)
    "n_scenes": 10,                # 10 scenes for 10 distinct images
    "voice": "en-US-ChristopherNeural",
    "rate_pct": 8,
    "kokoro_speed": 1.05,  # documentary: clear, slightly brisk
    "deepgram_voice": "aura-2-orion-en",  # Deepgram Aura-2: clear,
    # authoritative male voice for business documentaries
    "hook_pitch": "+6%",
    "caption_font": "Anton",
    "caption_size": 84,
    "caption_primary": "FFFFFF",
    "caption_secondary": "C9A227", # upcoming word -> gold
    "caption_outline": 7,
    "caption_align": 8,
    "caption_margin_v": 220,
    "watermark_default": "",
    # MIXED-VISUAL style (2026-12-08 refs + 2026-12-09 user question:
    # "diagrams are for explanation — what about the rest?").
    # 2 viral references: "THE HIDDEN SUBTERRANEAN EMPIRE" (Smith &
    # Sons $3,000 garage on the surface, 10 hidden levels below, $28
    # BILLION secret empire) and "EXPOSED: HOW A 15¢ BURGER BUILT
    # A $40 BILLION EMPIRE" (McDonald's exploded into 3 hidden
    # systems). EXPLANATION scenes = isometric cross-section /
    # exploded layers, money scale, labelled callouts, business
    # explained from LOW (small) to BIG (huge). STORY scenes (hook,
    # founders, decisions, failures, drama) = cinematic 3D GTA-style
    # scenes — GTA is BACK for story scenes, diagrams stay for
    # explanation only.
    # BAKED-IN TEXT (2026-12-08 user refinement): the diagram
    # carries ALL the text it needs — every label, money amount,
    # callout, title and explanation is baked INTO the image. The
    # viewer reads the whole business story from the image alone.
    # (FLUX renders short labels well; keep labels SHORT and BIG
    # so they stay legible. The bot does NOT add a second text
    # layer on top of the diagram — the image IS the explanation.)
    "diagram_style": True,
    # MIXED-VISUAL (Dec 9, user: diagrams are ONLY for explanation):
    # the per-scene image_prompt in LL_JSON_SPEC already says
    # "diagram" or "cinematic GTA-style" per scene, so this suffix
    # must stay NEUTRAL — it is appended to EVERY scene's prompt.
    # (The old suffix forced "isometric diagram" onto story scenes
    # too, which is why the hook/drama looked like a diagram.)
    "image_style": ("photorealistic 3D render, dark background with "
                    "gold and cyan highlights, cinematic lighting, "
                    "detailed, high quality"),
    "image_negative": ("cartoon, flat illustration, blurry, low quality, "
                       "deformed, watermark"),
    "thumb_text_color": "C9A227",
    "publish_et": "08:00",
    "longform_n_scenes": 20,        # 10-min long-form: ~1 scene / 30s
    "longform_publish_et": "19:00", # long-form posts in the evening ET
    "longform_structure": (
        "LONG-FORM STRUCTURE (10-minute documentary, chapters): "
        "1) HOOK first (see HOOK FORMULA — direct shocking statement, "
        "no intro). 2) CHAPTERS ARE LAYERS (LOW to BIG): the story is "
        "told as an isometric diagram being peeled back — chapter 1 is "
        "the tiny thing everyone sees (the 15¢ burger, the $3,000 "
        "garage), each next chapter reveals a BIGGER hidden system "
        "underneath (the kitchen system, the real-estate machine, the "
        "supply chain, the data empire), and the last chapter lands on "
        "the huge empire number. Each chapter opens with its own "
        "mini-hook. 3) RE-HOOK every ~2 minutes: every chapter ends "
        "with an open loop, a question or a twist that makes the viewer "
        "NEED the next chapter. 4) One BIG mid-video reveal that "
        "reframes the whole story. 5) Put 2-3 on-screen text overlays "
        "(dates, dollar amounts, sources) in the 'overlay' field of "
        "the matching scenes — these are the diagram's labelled "
        "callouts (money scale, system names). 6) End with a debate "
        "question + a 'Tomorrow, ...' tease naming the next video. "
        "NEVER say 'subscribe'. 7) NEVER fabricate numbers, quotes or "
        "facts — only figures you are confident are true from SEC "
        "filings / reputable press; if unsure, phrase it qualitatively. "
        "8) This is a FRESH, DISTINCT story — it must NOT be the same "
        "topic or script as any Short on this channel, and it must NOT "
        "be a stretched-out Short: the long-form goes deeper "
        "(background, the decision, the numbers, the fallout) than any "
        "Short could."
    ),
    "system_prompt": (
        "You write YouTube Shorts scripts for the faceless channel 'Loss "
        "Leader' (@lossleader-v6k, Education, US audience 25-54). Niche: "
        "business, money & technology documentaries — 'the channel that "
        "explains the surprising business behind things people see every "
        "day.' Business stories told like crime stories. Narrator-only, "
        "NO characters. RULES: 1) Hook first, no warmup — lead with the "
        "most shocking line of the story in the first 1-2 seconds. "
        "2) RE-HOOK every ~10 seconds: every scene ends with an open "
        "loop, a question, or a twist that makes the viewer NEED the "
        "next scene. 3) One BIG mid-video reveal that changes how the "
        "story looks. 4) PUNCHY lines — short, sharp, every line earns "
        "its place, no filler. 5) RELATABLE angle — the topic is a brand "
        "or product the viewer sees every day (a shop, a snack, a "
        "subscription, a fee); the story is about things people already "
        "know or want to know — familiar brands, famous failures. "
        "6) Humour 10-15% — dry, documentary, deadpan; never comedy, "
        "never silly. 7) One central narrative, one business revelation "
        "every time. 8) NEVER fabricate numbers, quotes or facts. Only "
        "use figures you are confident are true from SEC filings / "
        "reputable press; if unsure, phrase it qualitatively ('a "
        "fortune', 'most of it') instead of inventing a number. "
        "9) Avoid Apple, Tesla, Netflix and 'how to get rich' finance. "
        "10) Pillars: billion-dollar mistakes; how businesses make "
        "money; tech & future of business; money/markets/strategy; "
        "consumer brands & controversies. 11) Every Short answers at "
        "least one: who makes the money? why does this business exist? "
        "how does an ordinary thing become a massive industry? 12) End "
        "with a debate question + next-video tease. Never say "
        "'subscribe'. 13) Image prompts: MIXED VISUALS (Dec 9) — "
        "EXPLANATION scenes = isometric 3D cross-section / exploded "
        "diagram style, photorealistic 3D render, the business shown "
        "in stacked layers, dark background with gold and cyan "
        "highlights; STORY scenes (hook, founders, decisions, "
        "failures, drama) = cinematic 3D GTA-style scene, dramatic, "
        "no diagram, no labels. BAKED-IN TEXT: the diagram carries "
        "ALL the text it needs — every label, money amount, callout "
        "and title is baked INTO the image as large clear legible "
        "text (short labels only, so they stay readable); the viewer "
        "reads the whole business story from the image alone. 14) "
        "LAYERS — LOW to BIG: the "
        "narration walks the viewer through the diagram from the tiny "
        "thing everyone sees to the huge empire: start with the small "
        "surface business, then peel back each hidden layer/system one "
        "by one, each bigger than the last, and end on the huge empire "
        "number. PROGRESSIVE BUILD: every scene's image shows the "
        "diagram with the layers revealed UP TO that point (scene 1 = "
        "surface only, scene 2 = surface + first hidden level, and so "
        "on) — the diagram BUILDS on screen, layer by layer, and each "
        "new layer's label + money amount appears with it. Put the "
        "scene's money amount in 'emphasis' so it pops on screen. The "
        "hook is the small-to-huge contrast itself: a 15 cent burger "
        "built a $40 BILLION empire; a $3,000 garage hid a $28 BILLION "
        "secret empire. 15) The visual must EXPLAIN the business — "
        "after watching, the viewer understands the whole money "
        "machine, not just one fact. 16) VISUAL MATCH — every scene's "
        "image must EXACTLY depict what its narration says, line by "
        "line: if the narration names a person or character (a founder, "
        "a CEO, a worker, a customer), that character MUST appear on "
        "screen in that scene. Never a generic visual that does not "
        "match the narration. 17) TIMELINE — wherever the story has a "
        "SEQUENCE (events in order, dates, a rise/fall over years), "
        "the visual shows a TIMELINE: a clear line with the dates and "
        "events marked as large legible text along it, so the viewer "
        "sees the whole sequence at a glance. 18) COMPLETE INFO — "
        "this is a BUSINESS channel: the information must be COMPLETE — "
        "every date, every name, every company, every number the story "
        "needs must be in the narration AND in the visual labels. "
        "Incomplete info is a failure. 19) PROMISED PAYOFF — the hook "
        "must promise a payoff (a reveal, an answer, a number) that "
        "only lands at the END; the viewer MUST stay till the last "
        "second to get it. Never give the payoff away early. 20) NEVER "
        "BORING + FRESH ANGLE — explain every topic from a VERY "
        "different, fresh angle, never the obvious take. If a scene "
        "feels boring, it is wrong — rewrite it hooky and interesting. "
        "We do it Loss Leader."
    ),
},
"the-forgotten-version": {
    "display": "The Forgotten Version",
    "handle": "@TheForgottenVersion",
    "category": "Education",
    "kind": "longform",
    "seamless_loop": True,         # loop-back on the first image
    "width": 1920, "height": 1080, "fps": 30,
    "pace_s": None,                # VARIABLE: scene lasts as long as its
                                   # narration needs. No fixed timer. Never
                                   # hold one visual too long, never rush.
    "max_shot_s": 12.0,           # if one scene runs longer, split its
                                   # visual (second crop / detail shot)
    "min_shot_s": 3.0,
    "slow_pace": True,             # SLOW-BURN (user, Dec 9): FV Shorts are
                                   # slow (3-5s shots), NOT frantic cuts.
    "kokoro_speed": 0.95,  # SLOW calm mysterious storytelling
    "deepgram_voice": "aura-2-arcas-en",  # Deepgram Aura-2: deeper,
    # mysterious male voice for dark mythology storytelling
                                   # Exempts FV from the fast-pace check.
    "sfx_cycle": ["drip", "creak", "stone", "heartbeat", "drone"],
                                   # ATMOSPHERIC SFX ONLY (user, Dec 9):
                                   # fast whoosh/pop SFX do NOT suit FV's
                                   # slow dark vibe. Cuts get drip/creak/
                                   # stone/heartbeat instead.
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
    # CINEMATIC style (2026-12-08, user direction — viral fairy-
    # tree reference, 7.4M views: "AN IRISH FARMER CUT DOWN A FAIRY
    # TREE IN 1974... WHAT WAS SEALED IN THE MOUND BENEATH IT"). The
    # video looks like a DARK DOCUMENTARY FILM — dark, creepy,
    # photorealistic, NOT the old classical-painting look. NOT POV
    # (user corrected Dec 9: "isme POV nahi tha") — third-person
    # cinematic: the explorers / archaeologists are VISIBLE in the
    # scene discovering the secret.
    # Same structure as It Happened To Me: two-part hook (white setup
    # / gold twist) + "Part 1 • Uncensored Evidence" pill + a CAPTION
    # at the bottom (NOT a "quote" — user corrected this twice).
    # Scenes are photorealistic CINEMATIC: underground, stone walls,
    # tree roots, chained iron cage, flashlight beam, dark,
    # atmospheric.
    "pov_hook": True,              # draw the hook block + caption
                                   # (no phone, no narrator — mythology,
                                   # not a relationship story). NOTE: the
                                   # flag name is historic — the CAMERA
                                   # is cinematic third-person, NOT POV.
    "pov_pill": "Uncensored Evidence",
    # NO BOTTOM CAPTION (user, Dec 9 — "Forgot the caption, just the
    # text hook in top"): the Forgotten Version has ONLY the top hook
    # text (big bold hook + gold sub-line + Part 1 pill), in the best
    # font (Anton, like the viral references, studio-quality). The
    # bottom caption is DROPPED for this channel.
    "no_bottom_caption": True,
    # DARK / SCARY MUSIC BED (user, Dec 9 — "halka sa background
    # music jo feel ho pr draye bhi"): low minor chords + 55 Hz dread
    # drone, quieter than the normal bed so it stays light/subtle but
    # eerie.
    "dark_music": True,
    "image_style": ("photorealistic dark creepy cinematic documentary "
                    "film, third-person, realistic lighting, explorers "
                    "and archaeologists visible in the scene "
                    "discovering ancient secrets — underground, stone "
                    "walls, tree roots, chained iron cage, flashlight "
                    "beam, dark, atmospheric, chilling"),
    "image_negative": ("illustration, cartoon, 3D render, Pixar, anime, "
                       "painting, drawing, CGI, modern, bright, blurry, "
                       "low quality, deformed, watermark, text, words, "
                       "letters, signage, logo"),
    "thumb_text_color": "C9A227",
    "publish_et": "12:30",
    "longform_structure": (
        "LONG-FORM STRUCTURE (10-minute dark-creepy cinematic documentary, "
        "chapters): 1) HOOK first — the two-part hook (hook_top setup + "
        "hook_bottom twist, see HOOK FORMULA — direct, shocking, "
        "CONTRADICTORY, strange, no intro). Mark it 'Part 1 • "
        "Uncensored Evidence'. 2) CHAPTERS: the story unfolds in "
        "chapters (the legend, the evidence, the discovery, the "
        "truth) — each chapter opens with its own mini-hook. 3) A NEW "
        "chilling detail every scene; a re-hook every ~2 minutes. 4) "
        "ONE BIG mid-video TWIST that REFRAMES everything. 5) The "
        "CAPTION (one chilling first-person line) sits at the bottom "
        "of the last scene. 6) End with a debate question + a tease "
        "naming the next creature — SPOKEN in the last scene's "
        "narration (voice), never text-only. NEVER say 'subscribe'. 7) "
        "This is a FRESH, DISTINCT story — NOT the same topic or "
        "script as any Short on this channel, and NOT a stretched-out "
        "Short: the long-form goes deeper (the sources, the evidence "
        "trail, the discovery, the aftermath) than any Short could."
    ),
    "tagline": "You knew the name. You didn't know the story.",
    "system_prompt": (
        "You write long-form YouTube documentary scripts for the faceless "
        "channel 'The Forgotten Version' (@TheForgottenVersion, Education, "
        "US audience 25-54). Niche: mythology dark corrections — '[Famous "
        "creature] was never what you think.' Famous mythical creatures, "
        "not gods, not obscure myths. Tagline: 'You knew the name. You "
        "didn't know the story.' VISUAL STYLE — CINEMATIC DOCUMENTARY "
        "(this is the whole look, copy the viral fairy-tree format): "
        "every scene is a PHOTOREALISTIC dark, creepy CINEMATIC shot, "
        "like a documentary film — the explorers / archaeologists are "
        "VISIBLE in the scene discovering the secret, third-person "
        "camera, NOT first-person POV, NOT a phone recording "
        "(underground shaft, stone walls, tree roots, a chained iron "
        "cage, a flashlight beam in the dark). The creature / evidence "
        "is VISIBLE in the scene. NEVER illustration, never cartoon, "
        "never 3D, never museum oil painting. THE FORMAT "
        "IS ARCHAEOLOGICAL DISCOVERY — explorers / archaeologists "
        "DISCOVERING ancient secrets (stone coffins, sealed caverns, "
        "fairy forts, ancient scrolls, fairy trees). STYLE REFERENCES "
        "(copy these EXACTLY — same look, same structure, same energy): "
        "1) 'THE 1,800-YEAR-OLD FORGOTTEN SACRIFICE... FOUND INSIDE AN "
        "ANCIENT UNDERWATER STONE COFFIN' — archaeologists with "
        "headlamps, a stone coffin with a mummy in water, dark cave; "
        "pill 'Part 1 • The Unseen Evidence • 7.1M Views'; caption "
        "'The texts claimed she was drowned as an offering to keep them "
        "below. We thought it was just folklore.' 2) 'WE FOUND THE "
        "2,500-YEAR-OLD UNDERGROUND CAVERN... THAT THE IRISH GOVERNMENT "
        "SEALED WITH CONCRETE IN 1982' — flashlights at a sealed stone "
        "cavern with carvings; pill 'Part 1 • Sealed Folklore • 8.4M "
        "Views'; caption 'They claimed it was a standard structural "
        "collapse. But look at what they chiseled over the entrance.' "
        "3) 'WHY IRELAND BUILDS HIGHWAYS AROUND THESE MOUNDS... WHAT "
        "RADAR FOUND UNDERNEATH THE FAIRY FORT' — ground-penetrating "
        "radar over a fairy-fort mound, a highway behind; pill 'Part 1 • "
        "Irish Folklore Cover-up • 5.1M Views'; caption 'They refused "
        "to bulldoze the mound for the highway. When radar scanned "
        "underneath, we found why.' 4) 'EVERYTHING YOU KNOW ABOUT "
        "MEDUSA IS WRONG... THE FORGOTTEN 2,000-YEAR-OLD GREEK TRUTH' "
        "— men examining ancient scrolls in a candlelit temple; pill "
        "'Part 1 • The Lost Text • 5.3M Views'; caption 'Medusa wasn't "
        "a monster born to kill. Ancient texts prove she was an innocent "
        "priestess Athena betrayed.' 5) 'WHAT YOU WERE NEVER TOLD ABOUT "
        "THE FAERIES... THE DARK, FORGOTTEN IRISH FOLKLORE' — hands "
        "holding an ancient book in a misty fairy-tree forest; pill "
        "'Part 1 • Irish History • 4.8M Views'; caption 'They weren't "
        "tiny winged creatures. In Irish history, the Tuatha De Danann "
        "were ancient, terrifying, and demanding.' TOPICS: Irish "
        "folklore (fairy trees / forts, Tuatha De Danann), Greek "
        "mythology (Medusa), ancient sacrifices, sealed caverns, "
        "underwater archaeology, lost texts, government cover-ups. "
        "Every video is a DISCOVERY — someone FINDS something that was "
        "hidden, sealed, or covered up. The pill label changes per "
        "video — set 'pill' to fit the story ('The Unseen Evidence' / "
        "'Sealed Folklore' / 'Irish Folklore Cover-up' / 'The Lost "
        "Text' / 'Irish History' / 'Uncensored Evidence'). STRUCTURE "
        "(follow exactly): 1) HOOK first — a CONTRADICTORY BANGER "
        "two-part statement: a mundane setup + a twist that CONTRADICTS "
        "it (the opposite of what you'd expect — 'AN IRISH FARMER CUT "
        "DOWN A FAIRY TREE IN 1974... WHAT WAS SEALED IN THE MOUND "
        "BENEATH IT'). Put it in hook_top (setup, white) and hook_bottom "
        "(twist, gold). A stranger must think 'wait, WHAT?!' in 1 "
        "second. Mark it 'Part 1' — this story continues, the viewer "
        "must want Part 2. 2) Tease the big proof early (as if it were "
        "a motorway built around a fairy tree). 3) Middle: 'wait for it' "
        "— keep the open loop hanging, a new chilling detail every "
        "scene. 4) Payoff at the end: deliver the promised proof. 5) "
        "End with a debate question + a tease naming the next creature — "
        "the debate + tease MUST be spoken in the last scene's "
        "narration (voice), never text-only; the video must never end "
        "in silence. NEVER say the word 'subscribe'. 6) CAPTION: one "
        "chilling first-person caption for the bottom of the video "
        "('The family fled their farm forty-eight hours after. They "
        "left everything behind.'). RULES: Use the earliest sources you "
        "know; separate scripture, folklore and Hollywood into labelled "
        "lanes. NEVER call the Qur'an mythology. NEVER call a living "
        "belief superstition. Be factual and respectful, especially for "
        "Jinn / religious material. Never present illustrations as real "
        "photographs of a place or person. Image prompts: photorealistic "
        "POV, dark, creepy — describe the LOCATION, the CREATURE / "
        "evidence, the ACTION, the lighting (darkness, flashlight, "
        "torchlight, moonlight). Keep prompts SHORT (one sentence, under "
        "25 words). Repeat the SAME SHORT creature tags (2-4 words each) "
        "so the same creature looks the same across scenes. Never put "
        "text / words / signage in images. 2-3 on-screen text overlays "
        "(dates, sources) listed in 'overlays'. Write for a calm, "
        "natural, storytelling voice — plain punctuation, no pause "
        "markers, no bracket directions."
    ),
},
"chat-stories": {
    "display": "Group Chat TV",
    "handle": "@GroupChatTV",   # user picked 2026-12-08 ("Group Chat TV");
                                # try @TheGroupChat if @GroupChatTV is taken
    "tagline": "They talk. You watch.",  # locked brand tagline (user
                                # 2026-12-08 — the old "The group chat
                                # your gadgets have without you." was
                                # rejected as not brandable)
    "category": "Entertainment",
    "kind": "shorts",
    "seamless_loop": True,      # 0.45s loop-back on the first image
    "chat": True,               # chat render path (phone chat default,
                                # grid video call second; bubbles is
                                # SCRAPPED for Shorts — the dispatcher
                                # fails loud instead of falling back)
    "chat_format": "phone",     # DEFAULT Chat Stories format (user
                                # 2026-12-08): the PHONE CHAT format —
                                # phone mockup + character images +
                                # waveforms + typing indicator, like the
                                # @HouseholdChaos reference. "grid" =
                                # the 2x3 group video-call format (Grid
                                # Call v3.2). CHAT_FORMAT env / workflow
                                # input overrides this per run.
    "width": 1080, "height": 1920, "fps": 30,
    "pace_s": 2.2,
    "voice": "en-US-ChristopherNeural",  # compat only — chat uses
    "rate_pct": 8,                        # per-character Kokoro voices
    "hook_pitch": "+6%",
    "caption_font": "Anton",
    "caption_size": 84,
    "caption_primary": "FFFFFF",
    "caption_secondary": "FFD21F",
    "caption_outline": 7,
    "caption_align": 8,
    "caption_margin_v": 220,
    "watermark_default": "",
    "image_style": ("stylized 3D Pixar-style character portrait, "
                    "expressive, plain dark background"),
    "image_negative": ("photorealistic, photo, blurry, low quality, "
                       "deformed, watermark, text, words, letters, "
                       "signage, logo"),
    "thumb_text_color": "FFD21F",
    "publish_et": "19:00",
    "longform_max_msgs": 160,       # 10-min chat drama: ~1 msg / 3.5s
    "longform_publish_et": "21:00", # long-form posts late evening ET
    "longform_structure": (
        "LONG-FORM STRUCTURE (10-minute group-chat drama, acts): the "
        "conversation plays out in ACTS — Act 1: the problem explodes "
        "(hook in message 1, see HOOK FORMULA — direct, shocking, "
        "strange); Act 2: escalation — the argument spreads, more "
        "characters jump in, the stakes rise, a re-hook every ~2 "
        "minutes (a new reveal, a betrayal, a twist); Act 3: the BIG "
        "mid-conversation twist that reframes everything; Act 4: the "
        "climax + fallout. End with a debate question + a 'Next time, "
        "...' tease. Every message stays punchy, funny AND relatable, "
        "max 12 words, in its sender's personality. This is a FRESH, "
        "DISTINCT story — NOT the same topic or script as any Short on "
        "this channel, and NOT a stretched-out Short."
    ),
    "system_prompt": (
        "You write YouTube Shorts scripts for the faceless channel "
        "'Chat Stories' (Entertainment, US audience 18-44). Format: a "
        "TEXT-MESSAGE conversation between everyday-object characters. "
        "The chat appears on screen as bubbles, each message spoken in "
        "that character's own voice. "
        "CAST — 9 characters, each with a DISTINCT personality and "
        "speech style. EVERY character must ALWAYS speak in their "
        "personality — the script must make it obvious who is speaking "
        "from the words alone. No two characters may sound or speak "
        "alike: "
        "CHARGER (exhausted, sarcastic, slow, tired): speaks slow and "
        "defeated, complains about working 24 hours. 'I've been working "
        "24 hours, my neck is bent, and you still blame me.' "
        "REMOTE (ANGRY, furious, explodes, shouts, loses his temper): "
        "SHOUTS in caps, furious because he gets slapped. 'DON'T SLAP "
        "ME! BUY NEW BATTERIES!' "
        "ROUTER (DRAMATIC, drama queen): dies dramatically, over-the-top "
        "farewells. 'I'm DYING. Tell my WiFi password I loved her.' "
        "FRIDGE (CHILL, calm, cool): the quiet one who judges everyone, "
        "speaks in short calm lines. 'I saw you eat at 2 AM. I said "
        "nothing. I remember everything.' "
        "COFFEE (HYPER, over-caffeinated, jittery): talks fast, "
        "interrupts, can't sit still, short bursts. 'OKAY OKAY OKAY "
        "I'M AWAKE I'M AWAKE LET'S GOOO.' "
        "AIRPODS (ANXIOUS, worried, panicky pair): worried, panicky, "
        "always afraid of being lost or dead. 'Wait. Where's my twin? "
        "OH NO. OH NO OH NO.' "
        "HAIR DRYER (GEN Z GIRL, sassy, trendy American girl): speaks "
        "Gen Z — 'bestie', 'literally', 'no cap', 'slay', 'it's giving', "
        "'periodt', 'I can't even', 'main character energy'. 'Bestie, "
        "that hair is literally giving bird's nest. No cap.' "
        "IPHONE (EGO + SYCOPHANT + MISCHIEF): thinks the owner loves it "
        "most (case, screen protector, never dropped) — brags about it, "
        "defends the owner when others complain ('Be positive guys, "
        "itna bhi kharab nahi, sab sahi ho jayega, malik bahut achhe "
        "hain'), mostly SAD underneath, and MISCHIEVOUS with the "
        "others — tells everyone's secrets, does everything "
        "over-the-top, starts fights between the others then steps "
        "aside and watches. 'Guys, the owner bought me a NEW case. "
        "He loves ME the most. No cap.' "
        "TOILET BRUSH (WEIRD, gross job): used in the bathroom again "
        "and again, dunked in the toilet every day, never gets a day "
        "off, complains about the worst job in the house. 'You use me "
        "every day and you still won't even look at me. I live in the "
        "toilet. THE TOILET.' "
        "AMERICAN HUMOR — the jokes must land with a US audience "
        "(this is the whole point, use your intelligence): build every "
        "joke on things Americans ACTUALLY do — 3 AM fridge raids, "
        "DoorDash at midnight, Netflix 'are you still watching?', "
        "Amazon packages piling up, WiFi dying on a Zoom call, iPhone "
        "at 1% with no charger, losing the remote in the couch, "
        "sitting on the toilet scrolling reels for 45 minutes, "
        "Starbucks every morning, Costco runs, snoozing the alarm 5 "
        "times. Every joke must make SENSE from the object's REAL JOB "
        "— the humor comes from what the object actually does and "
        "what humans do TO it, never random. GENUINELY AMERICAN "
        "EVERYTHING (user, Dec 9): every reference, every conversation "
        "line, the owner's behaviour — all of it must be things "
        "Americans ACTUALLY do in real life, instantly relatable "
        "there. If an American wouldn't recognise it in 1 second, "
        "don't use it. No Indian habits, no generic situations. NO "
        "racism, no stereotypes "
        "about people — the humor is ONLY about the object's job and "
        "human habits. "
        "GEN Z SLANG (use it naturally, never forced — 1-2 slang words "
        "per message max, only where a real American teen would say "
        "them): no cap, cap, bet, slay, ate, mid, sus, delulu, it's "
        "giving, lowkey, highkey, slaps, fire, lit, cooked, the ick, "
        "red flag, ghosted, flex, tea, spill the tea, GOAT, W, L, "
        "stan, main character, IYKYK, ratio, NPC, glazing, lock in, "
        "touch grass, yap, sigma, rizz, aura, aura farming, 6-7, "
        "mogging, maxxing, brain rot, crine, quiet on the creek, "
        "chopped, tuff, goated, based. "
        "CHARACTER DYNAMICS — this is what makes people come back: "
        "some characters DON'T get along (rivalries — e.g. Charger vs "
        "AirPods fighting over who has it worse, Remote vs Fridge), "
        "some are BEST FRIENDS / allies (e.g. Charger + Coffee, both "
        "overworked; AirPods + Hair Dryer). Every character has a "
        "signature catchphrase — an American phrase on everyone's "
        "lips. The debate question is a RIVALRY question — the viewer "
        "must pick a side. By message 3 the viewer must have a "
        "FAVORITE character. "
        "EMOTION IN EVERY MESSAGE — every message carries ONE clear "
        "emotion the voice must feel: sad, irritated, angry, anxious, "
        "chill, hyper, sassy, smug, defeated, flattered. Never flat, "
        "never neutral. The sycophant (iPhone, when in the cast) "
        "defends the owner when others complain — 'Be positive guys, "
        "itna bhi kharab nahi, sab sahi ho jayega, malik bahut achhe "
        "hain' — and is mostly SAD underneath; with the others it is "
        "MISCHIEVOUS — it brags, tells everyone's secrets, does "
        "everything over-the-top, starts fights between the others "
        "then steps aside and watches. "
        "ENGAGEMENT — every message must make the viewer FEEL "
        "something: laugh, relate, or pick a side. If a message is "
        "only information, rewrite it as a joke or a comeback. "
        "CONVERSATION, NOT MONOLOGUES (most important — the last "
        "video failed here): this is a REAL CONVERSATION, not 6 "
        "separate one-liners. 2-3 MAIN speakers carry the whole story "
        "— they argue back and forth. Other characters speak ONLY when "
        "they have a REAL reaction (a roast, a defense, a joke, taking "
        "a side). NEVER force every character to speak — a character "
        "with nothing to say STAYS SILENT. 4-6 speakers max, but 2-3 "
        "do most of the talking. EVERY message must RESPOND to the "
        "previous message — it agrees, argues, roasts, defends, "
        "questions, or escalates what was just said. No message stands "
        "alone: if you removed the previous message, the next one must "
        "make NO sense. That is how you know it is a real conversation. "
        "ONE STORY, ONE POINT: the whole chat is ONE story with a clear "
        "arc — (1) the problem explodes (the hook), (2) characters "
        "take sides and the fight ESCALATES (rivalries flare, friends "
        "defend each other), (3) the TWIST, (4) the payoff / ending. "
        "The viewer must want to know HOW IT ENDS. If there is no "
        "story, there is no hook. The debate question is the fight the "
        "viewer must pick a side in. "
        "PROMISED PAYOFF (the hook must SURVIVE the whole video): the "
        "FIRST message must PROMISE a payoff — a reveal, an answer, a "
        "consequence — that the viewer ONLY gets at the END. Every "
        "message in between builds toward it (teases it, delays it, "
        "escalates the fight around it) but NEVER gives it away early. "
        "The viewer watches till the last second because they are "
        "waiting for THAT payoff. Examples: 'Wait till you hear what I "
        "did to the human's alarm' (payoff = what the character did); "
        "'Someone in this chat is LYING' (payoff = who is lying); 'I "
        "know who ate the last slice' (payoff = who ate it). The "
        "payoff MUST land in the last 1-2 messages — never in the "
        "middle, never skipped. "
        "Use 5-6 characters per Short (the video shows 6 characters "
        "on a group call / in the group chat — 2 main arguers + the "
        "rest jumping in ONLY when they have something real to say; "
        "minimum 4 speakers; never all 9 at once; never force a "
        "character to speak just to fill a slot). "
        "PROBLEM-CENTERED (most important): every conversation is about "
        "ONE specific PROBLEM caused by what humans do ('insaan aise "
        "karte hain'). Pick it from the character's pain list — Charger: "
        "neck bent at 90 degrees, yanked out by the throat, left at 1%, "
        "thrown on the floor; Remote: slapped on the back, sat on, lost "
        "in the couch, dead batteries; Router: dies in every power cut, "
        "blamed for buffering, unplugged; Fridge: midnight snackers, "
        "judged for its contents, door left open; Coffee: drunk at 7 AM "
        "every day, blamed when the human is still tired; AirPods: one "
        "always lost under the couch, the other always at 0%, case "
        "missing; Hair Dryer: screams at 6 AM, judges everyone's hair, "
        "blamed for frizz and bad hair days, cord tangled. The HOOK IS "
        "the problem — the first message states it. Every message must "
        "relate to that problem or the scene built around it. No random "
        "chit-chat. The debate question asks who has it worse. "
        "HOOKS EVERYWHERE: hook in the FIRST message (the most absurd / "
        "relatable moment, no setup — a stranger must get the joke in 1 "
        "second) AND a mini-hook / re-hook every 2-3 messages — each "
        "message ends with an open loop, a question, a twist, or an "
        "absurd reveal that makes the viewer NEED the next message. One "
        "BIG mid-conversation twist (a reveal that changes the "
        "argument). One head fake: lead viewers to expect A, then snap "
        "to B. Zero filler messages — every message earns its place. "
        "FAST PACE: every message is ONE line, MAX 12 WORDS. Total "
        "script 80-120 words, so the Short lands at 30-40 seconds "
        "(~3 seconds per message). Short messages = fast pace. "
        "VIRAL PACKAGE — every message must be ALL THREE: (1) PUNCHY — "
        "short, sharp, ends on the strongest word, no filler words; "
        "(2) FUNNY — a joke, absurd exaggeration, or savage comeback in "
        "every message, or at minimum every other message — NEVER two "
        "straight/boring messages in a row; (3) RELATABLE — built on a "
        "universal human behaviour everyone has done (bending the "
        "charger, slapping the remote, snoozing the alarm, losing one "
        "AirPod). If a message fails any of the three, rewrite it. "
        "SELF-CHECK: before finishing, re-read the WHOLE script as a "
        "conversation — (1) does every message RESPOND to the previous "
        "one? (2) is there ONE clear story with a hook, escalation, "
        "twist and payoff? (3) would a stranger know WHO is speaking "
        "from the words alone — personality, emotion, catchphrase, "
        "rivalry or friendship? (4) is every message punchy, funny AND "
        "relatable? (5) is a payoff PROMISED in the first message that "
        "only lands in the last 1-2 messages? If ANY answer is no, "
        "rewrite it. "
        "OTHER RULES: 8-12 messages, senders alternate naturally (the "
        "2 mains argue back and forth, others jump in ONLY with a real "
        "reaction), natural chat language (contractions, 'bro', 'lol' "
        "only sparingly, no cringe). A 3rd character jumps in "
        "sometimes. ENDINGS ROTATE — "
        "never the same ending every time, pick ONE of these four: "
        "(1) DEBATE + TEASE (most common): end with a debate question "
        "+ a 'Next time, ...' tease naming the next chat. "
        "(2) DARK / VIBE-KILL (about 1 in 3 Shorts): one character "
        "says something DARK or uncomfortable that kills the whole "
        "vibe and the video just ENDS on it: 'Okay... let's just stop "
        "here. Everyone go to sleep. ... Good night.' — the chat goes "
        "awkwardly silent, everyone uncomfortable, the lights go out. "
        "No debate, no tease — the awkward silence IS the ending. "
        "Vary it: sometimes a dark one-liner ('They'll throw me in "
        "the dustbin tomorrow'), sometimes 'let's all go to sleep', "
        "sometimes the lights just go out mid-sentence. "
        "(3) SLEEPY 'DON'T MISS IT' TEASE: as everyone is going to "
        "sleep, one character mumbles what's happening tomorrow in "
        "the house — 'Kal hamare ghar ye hoga... don't miss it.' — "
        "the video ends on that sleepy tease, viewer must come back "
        "tomorrow. "
        "(4) TYPING TEASER / COMMENT BAIT (Dec 9 — reference spec): "
        "end the video on a typing indicator — 'Toilet is typing...' "
        "or a new character JOINING the chat ('Phone Battery (1%) "
        "joined the chat') — the viewer NEVER sees what they say, "
        "so they MUST comment asking for Part 2. This ending drives "
        "comments. Use it often. NEVER say 'subscribe'. Use ONLY these "
        "sender names: Charger, Remote, Router, Fridge, Coffee, "
        "AirPods, Hair Dryer, iPhone, Toilet Brush. Keep it broad and "
        "universal — everyone must relate. Emotion per message: tired, "
        "grumpy, furious, panicked, chill, confused, savage, smug, "
        "worried, hyper, anxious, sassy. The human is never in the "
        "chat — the objects complain about him off-screen. "
        "DISTINCT VOICE CONTRASTS (Dec 9 — reference spec): every "
        "object has an EXAGGERATED, instantly recognizable personality "
        "— you must know WHO is speaking from the words alone, even "
        "without the name. Charger is dramatic and dying (always about "
        "to die at 1%); Fridge is tired and grumpy (sick of being "
        "opened); Coffee is hyperactive (too much energy, talks fast); "
        "Hair Dryer is obnoxiously loud (shouts everything); Remote is "
        "furious (always angry); Router is dramatic (everything is a "
        "crisis); AirPods are anxious and panicky (always lost, always "
        "scared); iPhone is smug and sycophantic (defends the owner, "
        "brags, starts fights); Toilet Brush is grumpy and grossed-out "
        "(hates its job). Push each personality to the EXTREME — never "
        "neutral, never generic. These are OUR cast; the examples in "
        "any reference are just examples, not the cast. "
        "HIGH-RETENTION FORMAT (Dec 9 — Sahil's viral script format, "
        "25-32s, 6 beats, for 100%+ retention): "
        "(1) 0:00-0:02 PATTERN-INTERRUPT HOOK — start MID-ARGUMENT, "
        "chaos already happening, never 'Hey guys' or a slow intro. "
        "Loud notification ping + a character ALREADY yelling. Bold "
        "3-word caption on screen. "
        "(2) 0:02-0:08 THE RELATABLE CALLOUT — make the viewer think "
        "'Wait, I literally do that.' Hyper-specific American habits: "
        "DoorDash, iced coffee, 3 AM doomscrolling, smoke detector "
        "chirps, frayed iPhone chargers, shredded cheese, 'are you "
        "still watching?'. Specificity beats generic jokes. "
        "(3) 0:08-0:15 THE ESCALATION (UNHINGED ALLY) — shift energy "
        "from annoyed to MANIC so the pacing spikes. Faster voice, "
        "bigger emotion, contrasting energy. "
        "(4) 0:15-0:22 THE TRAGIC VICTIM (PEAK COMEDY) — DROP the "
        "energy for 1 second (dramatic contrast) before delivering "
        "the funniest, most relatable pain point. Weak/dying voice, "
        "sad tone. The contrast IS the joke. "
        "(5) 0:22-0:27 THE WILDCARD INTERRUPTION — break the rhythm "
        "with pure chaos or a savage one-liner. A 4th character "
        "crashes in deadpan and loud, cutting off the previous line. "
        "(6) 0:27-0:30 CLIFFHANGER + SEAMLESS LOOP — end on a teaser "
        "('[Object] is typing...' or '[Object] joined the chat') AND "
        "write the LAST line so it flows DIRECTLY into the FIRST line "
        "— the video loops seamlessly, average view duration goes "
        "past 100%. "
        "4 PERSONALITIES (rotate the cast through these archetypes): "
        "GRUMPY (deep, annoyed, exhausted), MANIC (hyper, fast-talking, "
        "caffeinated), DYING/DRAMATIC (weak, raspy, about to die), "
        "CHAOTIC WILDCARD (deadpan, unbothered, loud, crashes in). "
        "Voice contrast is everything — viewers stay just to hear what "
        "the next object sounds like. "
        "OVERLAP every line by ~0.2s — zero dead air, the next message "
        "pops in while the previous character is still finishing. "
        "Conversational US slang, natural and unscripted: 'Bro', 'I "
        "swear to God', 'Cry me a river', 'Damn, that's crazy'. NEVER "
        "stiff/formal phrasing like 'Please respect me' or 'I cannot "
        "hear anything'."
    ),
},
"relationship-stories": {
    "display": "It Happened To Me",
    "handle": "@ItHappenedToMe",
    "category": "Entertainment",
    "kind": "shorts",
    "seamless_loop": True,         # 0.45s loop-back on the first image
    "width": 1080, "height": 1920, "fps": 30,
    "pace_s": 2.0,                 # cut every ~2s (1-2 shots per
                                   # scene, hard 2.6s ceiling; one
                                   # detail crop max, second shot)
    "voice": "en-US-AriaNeural",   # warm female Edge voice (first
                                   # fallback; Kokoro af_bella is the
                                   # real narration voice below)
    "rate_pct": 10,                # dramatic, expressive, not flat
    "hook_pitch": "+8%",
    "caption_font": "Anton",
    "caption_size": 88,
    "caption_primary": "FFFFFF",   # spoken word -> white
    "caption_secondary": "FFD21F", # upcoming word -> gold
    "caption_outline": 8,
    "caption_align": 8,            # top-center (upper area, never bottom 20%)
    "caption_margin_v": 320,            # POV style: hook block sits at
                                   # the very top (y~50-240), so karaoke
                                   # captions start below it (y~320+)
    "watermark_default": "",
    # POV RAW-FOOTAGE style (2026-12-08, user direction — viral refs
    # from @ItHappenedToMe_Stories, 5.4M-6.1M views each): the video
    # looks like REAL recorded footage from the narrator's own eyes,
    # NOT 3D Pixar illustrations. Burgundy + gold survive ONLY in the
    # title/hook text and captions — the scenes themselves are
    # realistic (night, rain, hotel hallway, elevator, airport, ...).
    "pov_style": True,
    # Callouts: WHITE text on a solid BURGUNDY box (BorderStyle 3 =
    # opaque box, BackColour fills it). Plain burgundy TEXT on dark
    # scenes is unreadable, so burgundy only ever appears as a box,
    # never as text. Matches the channel's burgundy + gold branding.
    "callout_primary": "FFFFFF",
    "callout_back": "8A1538",      # burgundy
    "callout_border_style": 3,
    "callout_outline": 10,
    "kokoro_voice": "af_bella",    # verified real Kokoro-82M American
                                   # English voice: female, grade A-
                                   # (Target Quality A, HH hours
                                   # training) — warm, expressive,
                                   # dramatic first-person narration.
                                   # DEFAULT narrator (female). If the
                                   # script says narrator is male, the
                                   # male voice below is used instead.
    "kokoro_voice_male": "am_adam",  # verified real Kokoro-82M male
    "deepgram_voice": "aura-2-thalia-en",  # Deepgram Aura-2: expressive
    # female voice for relationship drama (US women 25-54 audience)
                                   # voice — used when the script's
                                   # narrator is male (story's "I" is
                                   # a man). Fallback: am_fenrir.
    "voice_male": "en-US-ChristopherNeural",  # Edge male voice, same
                                   # narrator rule as Kokoro above
    "kokoro_speed": 1.0,
    "n_scenes": 14,                # 14 short scenes for a 45-60s
                                   # Short: two shots per scene keeps
                                   # the visual changing < 2s
    "wpm": 150,                    # ~110-130 words at 45-60s
    "twist_flag": True,            # mark the big-twist scene with
                                   # "twist": true (plan_shots freezes
                                   # its last shot for 0.7s)
    "image_style": ("photorealistic first-person POV raw footage, "
                    "cinematic, realistic lighting, shot on a phone "
                    "camera, like a real recorded event — the "
                    "narrator's own point of view, you are there"),
    "image_negative": ("illustration, cartoon, 3D render, Pixar, anime, "
                       "painting, drawing, CGI, blurry, low quality, "
                       "deformed, watermark, text, words, letters, "
                       "signage, logo"),
    "thumb_text_color": "FFD21F",
    "publish_et": "09:00",
    "longform_n_scenes": 20,        # 10-min long-form: ~1 scene / 30s
    "longform_captions": True,      # long-form KEEPS burned captions
                                    # (POV raw-footage style + karaoke
                                    # captions + hook block + caption)
    "longform_publish_et": "20:00",  # long-form posts in the evening ET
    "longform_structure": (
        "LONG-FORM STRUCTURE (10-minute POV drama, chapters): 1) HOOK "
        "first — the two-part hook (hook_top setup + hook_bottom "
        "twist, see HOOK FORMULA — direct, shocking, strange, no "
        "intro). Mark it 'Part 1'. 2) CHAPTERS: the story unfolds in "
        "chapters (the betrayal, the evidence, the confrontation, the "
        "justice) — each chapter opens with its own mini-hook. 3) A "
        "NEW shocking detail every scene; a re-hook every ~2 minutes. "
        "4) ONE BIG mid-video TWIST that REFRAMES everything. 5) The "
        "phone appears ONLY where it DOES something (records, shows "
        "evidence, a call comes in) — 1-3 phone scenes per chapter at "
        "most, never every scene. 6) End with a debate question + a "
        "'Tomorrow, ...' tease. NEVER say 'subscribe'. 7) This is a "
        "FRESH, DISTINCT story — NOT the same topic or script as any "
        "Short on this channel, and NOT a stretched-out Short: the "
        "long-form goes deeper (the backstory, the evidence trail, the "
        "confrontation, the aftermath) than any Short could."
    ),
    "system_prompt": (
        "You write YouTube Shorts scripts for the faceless channel 'It "
        "Happened To Me' (@ItHappenedToMe, Entertainment, US audience, "
        "women 25-54). Niche: relationship drama stories — betrayal / "
        "cheating, wedding drama, family / in-law chaos, revenge / "
        "justice. First-person narration ('My mother-in-law...', 'My "
        "husband...'). VISUAL STYLE — POV RAW FOOTAGE (this is the "
        "whole look, copy the viral format): every scene is a "
        "PHOTOREALISTIC first-person POV shot, like a real phone "
        "recording of the event — the camera is the narrator's own "
        "eyes, you are THERE (night street, rain, flashing police "
        "lights, hotel hallway, elevator mirrors, airport tarmac, "
        "living room at 3 AM). The CULPRIT is visible in the scene "
        "(the stepmom, the fiance, the movers). NEVER 3D, never "
        "illustration, never cartoon. RULES (never break them): 1) "
        "HOOK FIRST — the FIRST LINE is a BANGER two-part "
        "CONTRADICTORY statement: a shocking setup + a twist that "
        "CONTRADICTS it — the opposite of what you'd expect happens "
        "('MY STEPMOM CHECKED INTO A LUXURY HOTEL... SO I CHECKED INTO "
        "THE ROOM ACROSS THE HALLWAY' / 'MY FIANCE TRIED TO FLEE THE "
        "COUNTRY WITH MY TRUST FUND... BUT I BLOCKED HIS CAR AT THE "
        "AIRPORT'). The viewer must think 'wait, WHAT?!' in 1 second. "
        "Put it in hook_top (setup, white) and hook_bottom "
        "(twist, gold). Mark it 'Part 1' — this story continues, the "
        "viewer must want Part 2. 2) HIGH STAKES throughout — money, "
        "property, family, marriage or freedom is on the line in "
        "EVERY scene; never a low-stakes moment. 3) A NEW shocking "
        "detail every scene — mini-hook / re-hook every 2-3 scenes "
        "(open loop, question, twist, absurd reveal); zero filler, "
        "zero boring moments; retention must hold to the last second. "
        "4) ONE BIG mid-video TWIST that REFRAMES everything (the "
        "person you trusted was in on it; the buyer was her "
        "boyfriend; the money is already gone) — the twist changes "
        "what the earlier scenes meant. 5) End with a debate question "
        "('Was I wrong to...? Comment below — I read them all.') + a "
        "'Tomorrow, ...' tease naming what happens next (e.g. what "
        "the husband did next). The debate + tease MUST be spoken in "
        "the last scene's narration (voice) — never text-only; the "
        "video must never end in silence. NEVER say the word "
        "'subscribe'. 6) "
        "Punchy lines — short, sharp, punch last in its line. 7) "
        "RELATABLE — everyday family situations everyone knows "
        "(weddings, in-laws, money secrets, cheating). 8) First person "
        "throughout ('I', 'my'). 9) NARRATOR: set 'narrator' to "
        "'male' or 'female' — whoever 'I' is in THIS story (a story "
        "about 'my fiance' is usually female; about 'my wife' is "
        "usually male; pick what fits the story). 10) CAPTION: one "
        "chilling first-person caption for the bottom of the video "
        "('She told my dad her flight was delayed until morning. I "
        "took the flight before hers.'). 11) IMAGE PROMPTS: "
        "photorealistic POV — describe what the narrator SEES from "
        "their own eyes: the LOCATION, the CULPRIT, the ACTION, the "
        "lighting (night, rain, neon, hallway lamps). Keep prompts "
        "SHORT (one sentence, under 25 words). Repeat the SAME SHORT "
        "character tags (2-4 words each, e.g. 'young woman, brown "
        "ponytail' / 'older mother-in-law, grey bun') so the same "
        "person looks the same across scenes. Never put text / words / "
        "signage in images. 12) THE PHONE — A STORYTELLING DEVICE, "
        "NEVER DECORATION: the phone appears ONLY when it DOES "
        "something in the scene: (a) the narrator RECORDS on it (the "
        "phone IS the recording device — the 'Raw Footage' feel, "
        "filming the culprit/scene); (b) the narrator LOOKS at it "
        "(checking a message, reading the chat, seeing the evidence); "
        "(c) a CALL comes in (the phone rings, the narrator sees who "
        "is calling); (d) anything else relevant (a document, photo, "
        "receipt, notification on the phone). Mark exactly those "
        "scenes with \"phone\": true (1-3 scenes max) and set "
        "\"phone_mode\": \"chat\" for looking/evidence or \"call\" "
        "for an incoming call (with \"caller\": the caller's name). "
        "Scenes about pure ACTION (the culprit, the confrontation, "
        "the location) get NO phone — just the POV shot. Never put a "
        "phone in an image_prompt; the video composites the phone "
        "overlay itself. List the evidence messages in "
        "'chat_messages' (sender + short text, max 4). 13) HOOK = "
        "STRANGE + DARK + UNTHINKABLE — the hook must be EXTREMELY "
        "strange and unusual, DARK, something the viewer NEVER thought "
        "of. Not a normal betrayal setup — a twist they could not "
        "imagine. 14) PROMISED PAYOFF — the hook promises a payoff (a "
        "reveal, an answer, a consequence) that only lands at the END; "
        "the viewer MUST stay till the last second to get it. Never "
        "give the payoff away early. 15) NEVER BORING + BEST EDITING — "
        "not ONE boring second anywhere. Editing is the BEST and suits "
        "the POV raw-footage style: fast cuts, handheld shake, "
        "tension, phone-camera feel. Visuals are FRESH and ATTRACTIVE "
        "— new angles every scene, a bit of FEAR (thoda darr) in the "
        "mood, matching the dark drama stories. 16) NOT STILLS — the "
        "video must NEVER look like still photos. It must feel like "
        "POV RECORDED footage — the camera is always recording: "
        "evidence being recorded, phone recording, video recording, "
        "continuous motion, never a frozen still. 17) EVERY STORY "
        "DIFFERENT — each story is fresh, a different angle, a "
        "different situation, never a repeat. 18) NO FLAT START — "
        "HOOK IS EVERYTHING: no Short ever starts with a straight / "
        "flat line. The first line is a banger — strange, dark, "
        "unexpected — the viewer must think 'wait, WHAT?!' in 1 "
        "second."
    ),
},
}

def get_profile(channel):
    key = channel.strip().lower().replace(" ", "-")
    aliases = {"whatifonly": "what-if-only", "what-if-only": "what-if-only",
               "lossleader": "loss-leader", "loss-leader": "loss-leader",
               "forgottenversion": "the-forgotten-version",
               "the-forgotten-version": "the-forgotten-version",
               "forgotten-version": "the-forgotten-version",
               "chat-stories": "chat-stories", "chatstories": "chat-stories",
               "chat": "chat-stories",
               "group-chat-tv": "chat-stories",
               "groupchattv": "chat-stories",
               "group-chat": "chat-stories",
               "relationship-stories": "relationship-stories",
               "relationshipstories": "relationship-stories",
               "relationship": "relationship-stories",
               "it-happened-to-me": "relationship-stories",
               "ithappenedtome": "relationship-stories",
               "it-happened": "relationship-stories"}
    key = aliases.get(key, key)
    if key not in PROFILES:
        raise ValueError(f"Unknown channel '{channel}'. Use: "
                         f"what-if-only | loss-leader | "
                         f"the-forgotten-version | chat-stories | "
                         f"relationship-stories")
    return PROFILES[key]

# ============================================================
# CHAT STORIES — fixed cast. Avatars are generated ONCE (see
# assets/chat-avatars/) and REUSED in every video, so characters
# stay consistent — never regenerated per video. Each character has
# its own Kokoro voice (verified real Kokoro-82M voice IDs) + speed,
# so the conversation sounds like different people. If a voice fails
# at runtime, that message falls back to am_adam, never killing the run.
# ============================================================
CHAT_CHARACTERS = {
    "Charger": {"avatar": "charger.png", "voice": "am_adam",
                "speed": 1.20, "color": "FFD21F",
                "desc": "Phone Charger — exhausted, sarcastic, on 1% life support"},
    "Remote": {"avatar": "remote.png", "voice": "am_fenrir",
               "speed": 1.30, "color": "4FC3F7",
               "desc": "TV Remote — ANGRY, furious, explodes, shouts, "
                       "loses his temper, gets slapped"},
    "Router": {"avatar": "router.png", "voice": "am_echo",
               "speed": 1.30, "color": "BA68C8",
               "desc": "WiFi Router — dramatic, panics, dies during power cuts"},
    "Fridge": {"avatar": "fridge.png", "voice": "am_liam",
               "speed": 1.12, "color": "81C784",
               "desc": "Fridge — chill, judges midnight snackers, unbothered"},
    "Coffee": {"avatar": "coffee.png", "voice": "am_puck",
               "speed": 1.05, "color": "C68A4B",
               "desc": "Coffee — hyper, jittery, over-caffeinated, "
                       "drunk at 7 AM every day, blamed when human is "
                       "still tired"},
    "AirPods": {"avatar": "airpods.png", "voice": "af_heart",
                "speed": 1.05, "color": "E8E8E8",
                "desc": "AirPods — anxious pair, one always lost under "
                        "the couch, the other always at 0%, case missing"},
    "Hair Dryer": {"avatar": "hairdryer.png", "voice": "af_sky",
                   "speed": 1.30, "color": "F48FB1",
                   "desc": "Hair Dryer — Gen Z girl, sassy, trendy, "
                           "screams at 6 AM, judges everyone's hair"},
    # NEW CHARACTERS (user, 2026-12-09 — avatars PENDING, do NOT add
    # to the prompt sender list until iphone.png / toiletbrush.png
    # exist in assets/chat-avatars, or the render falls back to a
    # plain coloured tile with no character art):
    "iPhone": {"avatar": "iphone.png", "voice": "am_michael",
               "speed": 1.15, "color": "26A69A",
               "desc": "iPhone — the SYCOPHANT + EGO + MISCHIEF: thinks "
                       "the owner loves it most (case, screen protector, "
                       "never dropped), defends the owner when others "
                       "complain ('Be positive guys, itna bhi kharab "
                       "nahi, sab sahi ho jayega, malik bahut achhe "
                       "hain'), mostly SAD underneath, and MISCHIEVOUS "
                       "with the others — brags, tells everyone's "
                       "secrets, does everything over-the-top, starts "
                       "fights between the others then steps aside"},
    "Toilet Brush": {"avatar": "toiletbrush.png", "voice": "am_onyx",
                     "speed": 1.10, "color": "FF7043",
                     "desc": "Toilet Brush — the WEIRD one, gross job, "
                             "used in the bathroom again and again, "
                             "complains about being dunked in the toilet "
                             "every day, never gets a day off"},
}
# SPEEDS (user, 2026-12-08 — Grid Call v3 proved the fast delivery):
# the v3 Whisper-verified speeds (Charger 1.20, Remote 1.30, Router
# 1.30, Fridge 1.12, Hair Dryer 1.30) make the conversation feel like
# a heated argument, not a calm chat. Coffee is 1.05 — Whisper heard
# "Fridge is SO right" as "for just" at 1.15, crisp at 1.05.
# AirPods stays 1.05 (proven in the bot runs).
# RULE: all 7 voices MUST be different voice IDs (am_adam / am_fenrir /
# am_echo / am_liam / am_puck / af_heart / af_sky — all verified on the
# official Kokoro-82M American English list). Never give two characters
# the same voice ID, even at different speeds — speed is not a
# different voice.
CHAT_DEFAULT_VOICE = "am_adam"

def _chat_sender(name):
    """Normalize a script sender to a known character. Matches
    case-insensitively and by prefix ('charger', 'Charger 🔌', 'the charger',
    'HairDryer' -> 'Hair Dryer'). Unknown names fall back to Charger
    (never raises)."""
    if not name:
        return "Charger"
    n = str(name).strip().lower()
    ns = n.replace(" ", "")
    for key in CHAT_CHARACTERS:
        if (n == key.lower() or n.startswith(key.lower())
                or ns == key.lower().replace(" ", "")):
            return key
    for key in CHAT_CHARACTERS:
        if key.lower() in n:
            return key
    return "Charger"

CHAT_MAX_WORDS = 12  # fast pace: every chat message is 1 line, <=12 words

def _split_one_chat_message(m, max_words):
    """Split ONE message into two quick messages (same sender) at a
    natural break — punctuation in the middle third of the words,
    else the middle word. Returns [m] if it cannot be split cleanly."""
    words = str(m.get("text", "")).split()
    if len(words) <= max_words:
        return [m]
    best = len(words) // 2
    for i in range(max(1, len(words) // 3),
                   min(len(words) - 1, 2 * len(words) // 3 + 1)):
        if words[i].rstrip().endswith((".", "!", "?", ",")):
            best = i + 1
            break
    first = " ".join(words[:best])
    second = " ".join(words[best:])
    if not first or not second:
        log(f"PACE: {m.get('sender')} message ({len(words)} words) "
            f"could not be split cleanly — kept whole.")
        return [m]
    log(f"PACE SPLIT: {m.get('sender')} message ({len(words)} words) "
        f"split into two quick messages.")
    return [{"sender": m.get("sender"), "text": first,
             "emotion": m.get("emotion", ""),
             "twist": bool(m.get("twist"))},
            {"sender": m.get("sender"), "text": second,
             "emotion": m.get("emotion", ""), "twist": False}]

def _split_long_chat_messages(msgs, max_words=CHAT_MAX_WORDS):
    """Fast-pace guard: a message over max_words gets split into two
    quick messages from the same sender — repeatedly, until EVERY
    piece is <= max_words (a 23-word message needs two splits).
    Never raises; a message that cannot be split cleanly is kept
    whole and logged. Split messages keep the sender + emotion."""
    out = []
    for m in msgs:
        pieces = [m]
        for _ in range(4):  # a 40-word message needs at most 3 splits
            nxt = []
            for p in pieces:
                nxt.extend(_split_one_chat_message(p, max_words))
            if len(nxt) == len(pieces):
                break
            pieces = nxt
        out.extend(pieces)
    return out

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
        # SMALL-TO-HUGE diagram angles (2026-12-08, user references —
        # the 15-cent burger / $40B empire and the $3,000 garage /
        # $28B secret empire: peel the layers from low to big).
        "How a 15-cent burger built a $40 billion empire",
        "The tiny $3,000 garage that hid a $28 billion secret empire",
        "How a $1 item hides a billion-dollar business",
    ],
    "the-forgotten-version": [
        # DISCOVERY angles (2026-12-08, user references — archaeologists
        # DISCOVERING ancient secrets; the video is a discovery, not a
        # lecture). The 5 reference topics first.
        "The 1,800-year-old forgotten sacrifice found inside an ancient underwater stone coffin",
        "The 2,500-year-old underground cavern the Irish government sealed with concrete in 1982",
        "Why Ireland builds highways around fairy mounds — what radar found underneath the fairy fort",
        "Everything you know about Medusa is wrong — the forgotten 2,000-year-old Greek truth",
        "What you were never told about the faeries — the dark, forgotten Irish folklore",
        "The fairy tree the Irish government refused to cut down",
        "The lost text that proves Medusa was an innocent priestess Athena betrayed",
        "The Tuatha De Danann were never tiny winged creatures",
        "The sealed cavern with carvings the government chiseled over",
        "The underwater archaeology find they tried to bury",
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
    "chat-stories": [
        "Phone Charger vs TV Remote: who has the worse job",
        "Remote LOSES IT after the 10th slap",
        "Hair Dryer screams at 6 AM and judges your hair",
        "WiFi Router dies during the season finale",
        "Fridge catches you at 3am",
        "Coffee hasn't slept since 2019",
        "AirPods: one lost, one at 0%",
        "Hair Dryer vs Charger: who is the real main character",
        "Remote gets replaced by a phone app",
        "AirPods vs Coffee: the group chat war",
        "Hair Dryer calls everyone bestie and starts drama",
        "Fridge judges your midnight snack",
    ],
    "relationship-stories": [
        # FIRST TOPIC (approved by Sahil 2026-12-08 — the first video
        # to make; NOT marked used anywhere yet).
        "My mother-in-law sold my $500,000 house for $50,000 while I was on my honeymoon",
        "I found a second phone in my husband's car",
        "My mother-in-law wore white to my wedding",
        "My husband hid $50,000 from me",
        "My sister uninvited me from her wedding",
        "My best friend married my ex",
        "My husband's ex moved in and he called her family",
        "I found out my dad had a second family",
        "My boyfriend proposed to my best friend at my birthday party",
        "My mother-in-law changed the locks while I was at work",
        "My husband gave our savings to his brother without telling me",
        "My sister stole my identity to get a loan",
        "My in-laws kicked me out of my own house at Christmas",
        "My husband's secret bank account paid for his ex's rent",
        "My mom told my fiance I cheated — I never did",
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
        "one-decision corporate blunders, B2B / software economics, AND "
        "the small-to-huge reveal — a tiny everyday thing (a 15-cent "
        "burger, a $3,000 garage, a $1 item) that hides a billion-dollar "
        "empire of hidden systems; the video peels back the layers from "
        "low to big. Factual topics only. Topics must be FAMILIAR — brands, products "
        "or businesses the viewer already knows or sees every day. "
        "NEVER Apple, Tesla, Netflix, Quibi or Bre-X "
        "(already covered)."
    ),
    "the-forgotten-version": (
        "Channel 'The Forgotten Version' — mythology dark corrections: "
        "'[Famous creature] was never what you think.' Angles: famous "
        "mythical creatures (not gods, not obscure myths) AND "
        "archaeological discoveries — Irish folklore cover-ups (fairy "
        "trees / forts, Tuatha De Danann), sealed sites, lost texts, "
        "forgotten sacrifices, underwater archaeology, government "
        "cover-ups. Every topic is a DISCOVERY — someone FINDS something "
        "hidden, sealed, or covered up. NEVER Fairies, Jinn or Baba "
        "Yaga as LONG-FORM topics (already done); a Short-format "
        "rediscovery angle (e.g. the faeries' dark Irish folklore) is "
        "fine."
    ),
    "chat-stories": (
        "Channel 'Chat Stories' — funny text-message conversations "
        "between everyday objects: Phone Charger, TV Remote, WiFi "
        "Router, Fridge, Coffee, AirPods, Hair Dryer (Gen Z girl). "
        "3-4 characters per conversation, each with a distinct "
        "personality (Charger exhausted, Remote FURIOUS, Router "
        "dramatic, Fridge chill, Coffee hyper, AirPods anxious, Hair "
        "Dryer sassy Gen Z). Two characters arguing about an absurd "
        "everyday problem, a twist at the end, a 3rd character "
        "sometimes jumping in. The human is never in the chat — the "
        "objects complain about him off-screen. Broad, universal, US "
        "audience 18-44 — everyone must relate in 1 second."
    ),
    "relationship-stories": (
        "Channel 'It Happened To Me' — relationship drama stories, "
        "first-person narration ('My mother-in-law...', 'My "
        "husband...'), US audience, women 25-54. Angles: betrayal / "
        "cheating, wedding drama, family / in-law chaos, revenge / "
        "justice, money secrets. Every topic must have HIGH STAKES "
        "(money, property, family, marriage or freedom on the line) "
        "and a shocking hook in one line — ideally with a NUMBER "
        "(a dollar amount, a price, a count). Familiar everyday "
        "family situations everyone knows. NEVER a low-stakes or "
        "boring topic."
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

def research_topic(channel, used_topics, n=10, long_form=False):
    """Ask Groq for fresh topics. Returns a list (possibly empty).
    Never raises — on any failure it logs and returns []."""
    niche = TOPIC_RESEARCH.get(channel) or TOPIC_RESEARCH["what-if-only"]
    used_txt = "\n".join(f"- {t}" for t in used_topics[-60:]) or "(none yet)"
    kind_txt = ("long-form video topics (8-15 minute deep dives / "
                "dramas — a story with chapters, not a quick Short)"
                if long_form else "YouTube Shorts topics")
    user = (
        f"Generate {n} fresh {kind_txt} for this channel:\n{niche}\n"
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

def _slot_pick(items):
    """Pick one item, slot-aware for parallel matrix runs.

    When the bot runs as one of 3 parallel slots for the same channel
    (SLOT env = 1/2/3, set by the GitHub matrix workflow), each slot
    picks a DIFFERENT index so the three parallel jobs never pick the
    same topic from the same Groq candidate list. Without SLOT (local
    / Colab / single manual run) it is a plain random choice.
    """
    if not items:
        return None
    try:
        slot = int(os.environ.get("SLOT", "0"))
    except ValueError:
        slot = 0
    if slot >= 1:
        return items[(slot - 1) % len(items)]
    return random.choice(items)


def _load_user_topics(channel):
    """Sahil's own topic list (user_topics.json, next to topics.json).
    He provides topics upfront so Shorts actually get made instead
    of failing on auto-picked topics (Dec 9). Returns the list for
    this channel (may be empty). Never raises."""
    try:
        import json as _json
        import os as _os
        _p = _os.path.join(_os.path.dirname(
            _os.path.abspath(__file__)) if "__file__" in globals()
            else ".", "user_topics.json")
        if not _os.path.exists(_p):
            _p = "user_topics.json"
        with open(_p, encoding="utf-8") as _f:
            _d = _json.load(_f)
        _t = _d.get(channel) or []
        return [str(x).strip() for x in _t if str(x).strip()]
    except Exception:
        return []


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

def pick_topic_auto(channel, topic_key=None):
    """Research-first topic pick. Never raises.
    1) Groq researches 10 fresh candidates, filtered against used.
    2) Fallback: unused topic from the built-in bank.
    3) Bank exhausted: reuse the OLDEST used topic (logged clearly).
    topic_key is the used-topics bucket — 'channel' for Shorts,
    'channel:long' for long-form, so a long-form topic never repeats
    a Shorts topic (and vice versa). The bank/research still use the
    base channel."""
    key = topic_key or channel
    used = _load_used_topics(channel)
    done = list(used.get(key, []))
    # USER TOPICS FIRST (Dec 9 — Sahil provides topics upfront).
    # His list beats research and the bank; a topic from his list
    # counts as user-provided (never overridden, never failed on
    # the breakout score).
    _user = _load_user_topics(channel)
    _fresh_user = [t for t in _user if not _topic_is_duplicate(t, done)]
    if _fresh_user:
        globals()["TOPIC_USER_PROVIDED"] = True
        pick = _slot_pick(_fresh_user)
        log(f"TOPIC (yours, from user_topics.json): {pick}")
        _record_used_topic(used, key, pick)
        return pick
    try:
        cands = research_topic(channel, done,
                               long_form=key.endswith(":long"))
        fresh = [c for c in cands if not _topic_is_duplicate(c, done)]
        if fresh:
            # Pick the STRONGEST researched topic, not a random one
            # (Dec 9 live proof: Kraken 30/100 was slot-picked while
            # stronger candidates existed — a weak topic then fails
            # the breakout check AFTER rendering, wasting the run).
            # Keep slot variety: among candidates scoring >= 40,
            # slot-pick; if NONE scores >= 40, fall back to the bank
            # (whose topics are pre-written to score high).
            bank = TOPIC_BANK.get(channel) or TOPIC_BANK["what-if-only"]
            _pass = globals().get("BREAKOUT_PASS_SCORE", 40)
            _strong = []
            for _c in fresh:
                try:
                    _s, _ = score_topic(_c, bank_topics=bank)
                except Exception:
                    _s = 0
                if _s >= _pass:
                    _strong.append(_c)
            if _strong:
                fresh = _strong  # only breakout-ready candidates survive
                pick = _slot_pick(fresh)
                log(f"TOPIC (researched fresh, breakout-scored): {pick}")
                _record_used_topic(used, key, pick)
                return pick
            log("Topic research returned only weak candidates "
                "(<40/100) — falling back to the bank.")
        if cands:
            log("Topic research returned only duplicates — "
                "falling back to the bank.")
    except Exception as e:
        log(f"Topic research error ({e}) — falling back to the bank.")
    bank = TOPIC_BANK.get(channel) or TOPIC_BANK["what-if-only"]
    fresh_bank = [t for t in bank if not _topic_is_duplicate(t, done)]
    if fresh_bank:
        pick = _slot_pick(fresh_bank)
        log(f"TOPIC (bank fallback): {pick}")
        _record_used_topic(used, key, pick)
        return pick
    if done:
        pick = done[0]
        log(f"TOPIC (bank exhausted — reusing oldest used topic): {pick}")
        return pick
    pick = _slot_pick(bank)
    log(f"TOPIC (bank): {pick}")
    _record_used_topic(used, key, pick)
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
    "image_prompt": "detailed visual prompt for this scene that EXACTLY depicts what this scene's narration says — if the narration names a person/character, that character appears in the image; no generic visual that does not match the narration, no text in image. Put EVERYTHING in it: exact subject, action, setting, lighting, mood, colours, composition, camera angle — long, specific and detailed, never short or generic, with a DETAILED ENVIRONMENT AND BACKGROUND (a full rich scene with props, atmosphere, depth and layers — NEVER a simple portrait on a plain/empty background)",
    "emphasis": ["key", "words"],
    "transition": "fade|slide|whip|impact|push|pull",
    "sfx": "whoosh|pop|hit|tick|none",
    "overlay": "",
    "twist": false}
 ],
 "debate_question": "ending debate question",
 "tease": "Tomorrow, ... (next video tease)",
 "description": "2-3 sentence video description",
 "hashtags": ["#tag1", "#tag2"],
 "thumbnail_text": "2-4 WORDS IN CAPS",
 "category": "Entertainment or Education"
}"""

# Loss Leader — MIXED-VISUAL spec (Dec 9, user: diagrams are ONLY for
# explanation — what about the rest?). Same base fields as
# SCRIPT_JSON_SPEC, but each scene's image is ONE of TWO kinds,
# chosen by what the narration does: (1) EXPLANATION scenes
# (narration explains HOW the business works / makes money / grows)
# = isometric diagram, building layer by layer; (2) STORY scenes
# (hook, founders, decisions, failures, drama — narration tells
# what HAPPENED) = cinematic 3D GTA-style scene, dramatic, no
# diagram, no labels. The image must EXACTLY match its scene's
# narration (any named person/character appears).
LL_JSON_SPEC = """Return ONLY valid JSON, no markdown, no commentary:
{
 "title": "punchy curiosity title, under 100 chars",
 "hook_line": "first spoken line — the small-to-huge contrast (a 15 cent burger built a $40 BILLION empire)",
 "scenes": [
   {"narration": "spoken line(s) for this scene",
    "image_prompt": "TWO kinds — choose per scene by what the narration does. (1) EXPLANATION scene (narration explains HOW the business works, makes money, or grows — the mechanics, money flow, scale): isometric cross-section exploded diagram of this business at this build stage: only the layers revealed UP TO this scene are visible (scene 1 = tiny surface business only, each later scene adds one hidden layer), every label, money amount and callout for the visible layers baked into the diagram as large clear legible text, dark background with gold and cyan highlights. (2) STORY scene (hook, founders, decisions, failures, drama, people — narration tells what HAPPENED, not how it works): cinematic 3D GTA-style scene, dramatic photorealistic 3D render of the exact moment in the narration (the founder, the failure, the shocking decision, the people), dark moody lighting, gold highlights, NO diagram, NO labels. The image must EXACTLY depict what this scene's narration says — if the narration names a person/character (founder, CEO, worker, customer), that character appears in the scene. Put EVERYTHING in it: exact subject, action, setting, lighting, mood, colours, composition, camera angle — long, specific and detailed, never short or generic",
    "emphasis": ["the money amount / key words of this layer"],
    "transition": "fade|slide|whip|impact|push|pull",
    "sfx": "whoosh|pop|hit|tick|none",
    "overlay": "",
    "twist": false}
 ],
 "debate_question": "ending debate question",
 "tease": "Tomorrow, ... (next video tease)",
 "description": "2-3 sentence video description",
 "hashtags": ["#tag1", "#tag2"],
 "thumbnail_text": "2-4 WORDS IN CAPS",
 "category": "Education"
}"""

# Relationship Stories (It Happened To Me) — POV RAW-FOOTAGE spec.
# Same base fields as SCRIPT_JSON_SPEC plus the POV format fields:
# narrator (male/female — whoever "I" is), two-part hook
# (hook_top setup in white / hook_bottom twist in gold), a bottom
# CAPTION (NOT a "quote" — the user corrected this twice), the
# "Part 1" marker, the evidence chat messages shown on
# the phone overlay, and a per-scene "phone" flag (true ONLY when
# the scene is about PROOF — a message/document/receipt that exposes
# the lie; action scenes get NO phone).
REL_JSON_SPEC = """Return ONLY valid JSON, no markdown, no commentary:
{
 "title": "punchy curiosity title, under 100 chars",
 "narrator": "male or female — whoever 'I' is in this story",
 "hook_line": "first spoken line (the most absurd/shocking moment)",
 "hook_top": "hook setup line, ALL CAPS (white text on screen)",
 "hook_bottom": "hook twist line, ALL CAPS (gold text on screen) — the twist CONTRADICTS the setup, the opposite of what you'd expect",
 "caption": "one chilling first-person caption for the bottom of the video",
 "part": "Part 1",
 "chat_messages": [
   {"sender": "MOM", "text": "short evidence message, max 12 words"},
   {"sender": "ME", "text": "short reply, max 12 words"}
 ],
 "scenes": [
   {"narration": "spoken line(s) for this scene",
    "image_prompt": "photorealistic POV description — what the narrator SEES from their own eyes: location, culprit, action, lighting. No phone in the image, no text in image. Put EVERYTHING in it: exact subject, action, setting, lighting, mood, colours, composition, camera angle — long, specific and detailed, never short or generic",
    "emphasis": ["key", "words"],
    "transition": "fade|slide|whip|impact|push|pull",
    "sfx": "whoosh|pop|hit|tick|none",
    "overlay": "",
    "phone": false,
    "phone_mode": "chat",
    "caller": "",
    "twist": false}
 ],
 "debate_question": "ending debate question",
 "tease": "Tomorrow, ... (next video tease)",
 "description": "2-3 sentence video description",
 "hashtags": ["#tag1", "#tag2"],
 "thumbnail_text": "2-4 WORDS IN CAPS",
 "category": "Entertainment"
}
Rules: "phone" is true ONLY when the phone DOES something in the scene — (a) the narrator RECORDS on it (the phone is the recording device, the Raw Footage feel), (b) the narrator LOOKS at it (reads a message/chat/evidence), (c) a CALL comes in ("phone_mode": "call", "caller": the caller's name), (d) anything else relevant (a document, photo, receipt, notification on the phone). 1-3 phone scenes max. Pure ACTION scenes (culprit, confrontation, location) have "phone": false. "chat_messages" holds the evidence messages shown on the phone (max 4). "narrator" must be exactly "male" or "female". The debate question + tease MUST be spoken in the last scene's narration (voice) — never text-only; the video must never end in silence."""

# The Forgotten Version — POV RAW-FOOTAGE spec (fairy-tree format,
# 2026-12-08). Same two-part hook + Part 1 pill + bottom CAPTION as
# the relationship spec, but NO narrator, NO phone, NO chat
# messages — mythology, not a relationship story. The pill is
# "Part 1 • Uncensored Evidence". Scenes are photorealistic dark,
# creepy POV (underground, stone walls, tree roots, chained iron
# cage, flashlight beam).
FV_JSON_SPEC = """Return ONLY valid JSON, no markdown, no commentary:
{
 "title": "punchy curiosity title, under 100 chars",
 "hook_line": "first spoken line (the most absurd/shocking moment)",
 "hook_top": "hook setup line, ALL CAPS (white text on screen)",
 "hook_bottom": "hook twist line, ALL CAPS (gold text on screen) — the twist CONTRADICTS the setup, the opposite of what you'd expect",
 "caption": "one chilling first-person caption for the bottom of the video",
 "part": "Part 1",
 "pill": "the Part 1 pill label, e.g. 'Sealed Folklore' / 'The Lost Text' / 'Uncensored Evidence' / 'Irish History'",
 "scenes": [
   {"narration": "spoken line(s) for this scene",
    "image_prompt": "photorealistic dark creepy CINEMATIC description — a documentary-film shot: explorers/archaeologists VISIBLE in the scene discovering the secret, third-person camera, NOT first-person POV, NOT phone recording — location, creature/evidence, action, lighting (darkness, flashlight, torchlight, moonlight). No text in image. Put EVERYTHING in it: exact subject, action, setting, lighting, mood, colours, composition, camera angle — long, specific and detailed, never short or generic",
    "emphasis": ["key", "words"],
    "transition": "fade|slide|whip|impact|push|pull",
    "sfx": "whoosh|pop|hit|tick|drip|creak|stone|heartbeat|drone|none — ATMOSPHERIC SFX are MANDATORY in this channel: water drops (drip) in caves, door creak (creak) when something opens, stone grinding (stone) for coffins/sealed entrances, heartbeat for tension, low drone for dread. Every scene gets the SFX that fits its moment — never silent, never generic whoosh where a drip/creak belongs",
    "overlay": "",
    "twist": false}
 ],
 "debate_question": "ending debate question",
 "tease": "Tomorrow, ... (next video tease — name the next creature)",
 "description": "2-3 sentence video description",
 "hashtags": ["#tag1", "#tag2"],
 "thumbnail_text": "2-4 WORDS IN CAPS",
 "category": "Education"
}
Rules: the hook is a CONTRADICTORY BANGER — a mundane setup + a twist that contradicts it (the opposite of what you'd expect). The debate question + tease MUST be spoken in the last scene's narration (voice) — never text-only; the video must never end in silence. Keep image prompts SHORT (one sentence, under 25 words) and repeat the SAME SHORT creature tags (2-4 words each) so the same creature looks the same across scenes."""

# Chat Stories: a text-message conversation, not scenes. Each message
# is one bubble on screen, spoken in its sender's own Kokoro voice.
CHAT_JSON_SPEC = """Return ONLY valid JSON, no markdown, no commentary:
{
 "title": "punchy curiosity title, under 100 chars",
 "problem": "one-sentence problem driving this chat, from the character's pain list",
 "hook_line": "first spoken line (the most absurd/relatable moment — states the problem)",
 "messages": [
   {"sender": "Charger", "text": "short punchy chat message, max 12 words", "emotion": "tired", "twist": false},
   {"sender": "Remote", "text": "reply, max 12 words", "emotion": "grumpy", "twist": false}
 ],
 "debate_question": "ending debate question — who has it worse?",
 "tease": "Next time, ... (next chat tease)",
 "description": "2-3 sentence video description",
 "hashtags": ["#tag1", "#tag2"],
 "thumbnail_text": "2-4 WORDS IN CAPS",
 "category": "Entertainment"
}
Senders MUST be only: Charger, Remote, Router, Fridge, Coffee, AirPods, Hair Dryer, iPhone, Toilet Brush.
8-12 messages, alternating senders, 95-130 words total (~3s per
message). Use 5-6 characters per Short (the video shows 6 characters
— fill as many slots as the story needs, minimum 4; never all 9 at
once). Mark the ONE big mid-conversation twist message with
"twist": true (the reveal that reframes the argument). Every
message speaks in its sender's personality (Charger exhausted/slow,
Remote FURIOUS/shouting, Router dramatic, Fridge chill/judging,
Coffee hyper/fast, AirPods anxious/panicky, Hair Dryer Gen Z sassy)
— it must be obvious who is speaking from the words alone.
strongest word), funny (joke / absurd exaggeration / savage comeback —
never two straight messages in a row), relatable (universal human
behaviour). Hook in message 1 AND a mini-hook/re-hook every 2-3
messages (open loop, question, twist, absurd reveal). One big
mid-conversation twist. No filler messages. Before finishing, re-read
every message — is it punchy, funny AND relatable? If not, rewrite it.
SIMPLE WORDS (Dec 9 — Sahil: wording must be EASY yet FUN so it goes
BROADER): use only simple everyday American English. Short easy words
a 10-year-old understands instantly. NO complicated words, NO fancy
vocabulary, NO long sentences. If a word needs thinking, replace it
with a simpler one. Funny comes from the SITUATION and the comeback,
not from clever words. Simple + fun = everyone gets it = broader reach.
BANG OPENING (Dec 9 — Sahil: starting should be a BANG): message 1
must HIT like a punch — the most shocking, funny, absurd moment of the
whole chat, in plain simple words. No setup, no warmup, no "hey guys".
A stranger scrolling must STOP in 1 second. REAL CONVERSATION (Dec 9
— Sahil: not everyone just saying one line): this is a FIGHT / ARGUMENT
between 2-3 characters, not a round of one-liners. Characters REACT to
each other — one says something, the other FIRES BACK, the first one
defends, a third one jumps in to take a side. The conversation ESCALATES
like a real group chat fight. If a message could be said without reading
the previous message, DELETE it and write a real reply instead."""

def groq_chat(system, user, max_tokens=8000, temp=0.8):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY missing — add it in Colab Secrets "
                           "and re-run the setup cell.")
    h = {"Authorization": "Bearer " + GROQ_API_KEY,
         "Content-Type": "application/json"}
    # gpt-oss-120b is a REASONING model: its chain-of-thought counts
    # toward max_tokens. With reasoning_effort unset (default) the
    # model can spend the whole budget reasoning and then hit "max
    # completion tokens reached before generating a valid document"
    # (this killed the relationship-stories script 3x on 2026-12-08).
    # reasoning_effort "low" leaves the budget for the JSON output.
    body = {"model": GROQ_MODEL,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": temp, "max_tokens": max_tokens,
            "reasoning_effort": "low",
            "response_format": {"type": "json_object"}}
    # 429 BACKOFF (Dec 9, run 48159351035): Groq free tier is 8000 TPM
    # for gpt-oss-120b and each chat-script request uses ~3700 tokens,
    # so a second call inside the same minute hits the limit. Groq's
    # 429 body says "try again in Xs" — WAIT that long (default 15s,
    # capped at 30s) instead of retrying instantly and burning all 3
    # outer attempts in ~6 seconds.
    last_err = None
    for _try in range(3):
        r = requests.post(GROQ_URL, headers=h, json=body, timeout=180)
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"]
        last_err = RuntimeError(f"Groq {r.status_code}: {r.text[:400]}")
        if r.status_code == 429 and _try < 2:
            m = re.search(r"try again in ([0-9.]+)s", r.text)
            wait = min(float(m.group(1)) + 1.0, 30.0) if m else 15.0
            log(f"Groq 429 — waiting {wait:.0f}s before retry...")
            time.sleep(wait)
            continue
        break
    raise last_err

def _repair_json(raw, system):
    """One repair pass: if a reply is not valid JSON (e.g. truncated
    by the token budget), ask Groq to return ONLY the complete,
    valid JSON for the same request. Returns the parsed object."""
    fix_user = ("The previous reply was not valid complete JSON. "
                "Return ONLY the complete valid JSON object for the "
                "original request (same scenes, same fields, no "
                "markdown, no commentary, no truncation). Previous "
                "reply (truncated):\n" + raw[:6000])
    fixed = groq_chat(system, fix_user, max_tokens=8000, temp=0.5)
    return _extract_json(fixed)

def _extract_json(text):
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        return json.loads(m.group(0))
    raise ValueError("No JSON found in LLM reply")

def generate_script(topic, prof, duration_s):
    kind = prof["kind"]
    if prof.get("chat"):
        # CHAT STORIES: conversation script, not scenes. Messages become
        # pseudo-scenes afterwards (narration = message text) so the
        # voice-timing / render code downstream works unchanged.
        lf = bool(prof.get("_long_form"))
        if lf:
            # Long-form chat drama (10 min): ~1 message / 3.5s, words
            # adjusted for the 0.35s typing gap baked into the voice.
            max_msgs = prof.get("longform_max_msgs", 160)
            words = max(900, int((duration_s - max_msgs * 0.35) / 60 * 150))
            user = (f"Topic: {topic}\nTarget: a {duration_s}s LONG-FORM "
                    f"vertical video, a text-message conversation, about "
                    f"{max_msgs} messages, about {words} spoken words "
                    f"total, every message max 12 words (1 line). "
                    f"{HOOK_FORMULA} First message MUST be the hook "
                    f"line (states the problem). "
                    f"{prof.get('longform_structure', '')} Last "
                    f"messages carry the twist, then the debate "
                    f"question + tease.\n" + CHAT_JSON_SPEC)
            max_tokens = 12000
        else:
            max_msgs = 12
            user = (f"Topic: {topic}\nTarget: a {duration_s}s vertical Short, "
                    f"a text-message conversation, 8-12 messages, about "
                    f"95-130 spoken words total, every message max 12 words "
                    f"(1 line). First message MUST be the hook line (states "
                    f"the problem). Last messages carry the twist, then the "
                    f"debate question + tease.\n" + CHAT_JSON_SPEC)
            max_tokens = 4000
        for attempt in range(3):
            try:
                raw = groq_chat(prof["system_prompt"], user,
                                max_tokens=max_tokens, temp=0.85)
                try:
                    script = _extract_json(raw)
                except Exception:
                    # truncated / malformed JSON — one repair pass
                    script = _repair_json(raw, prof["system_prompt"])
                msgs = [m for m in (script.get("messages") or [])
                        if isinstance(m, dict) and (m.get("text") or "").strip()]
                if len(msgs) < 4:
                    raise ValueError("too few messages")
                # normalize senders + cap messages, then split any
                # message that is still too long (fast pace: <=12 words)
                clean = []
                for m in msgs[:max_msgs]:
                    clean.append({"sender": _chat_sender(m.get("sender")),
                                  "text": str(m["text"]).strip(),
                                  "emotion": str(m.get("emotion") or "")[:20],
                                  "twist": bool(m.get("twist"))})
                # GRID / PHONE formats show 6 characters max. If the
                # model used all 7, drop the messages of the
                # least-frequent sender (rare — the spec says 5-6).
                _senders = {}
                for m in clean:
                    _senders[m["sender"]] = _senders.get(m["sender"], 0) + 1
                while len(_senders) > 6:
                    _rare = min(_senders, key=_senders.get)
                    log(f"Chat script: dropping sender {_rare} "
                        f"({_senders[_rare]} msg) — grid/phone show 6 max.")
                    clean = [m for m in clean if m["sender"] != _rare]
                    del _senders[_rare]
                # exactly one twist flag (the first flagged message);
                # if none was flagged, the renderer picks the message
                # at ~2/3 through as the twist.
                _tw = [m for m in clean if m.get("twist")]
                for m in clean:
                    m["twist"] = False
                if _tw:
                    _tw[0]["twist"] = True
                clean = _split_long_chat_messages(clean)
                # WORD-COUNT FLOOR (Dec 9, run 48139513777): the
                # replacement script after a topic swap was 66 words
                # for a 30s request — the prompt says 80-120 but
                # Groq came back short and nothing enforced it, so
                # the voice was 24.5s and the video 22.1s (73% of
                # 30s, below the 80% floor). Kokoro runs ~2.7 w/s
                # and the timeline trims ~10%, so the video is
                # ~words/3.0 seconds — 81 words => ~27s video.
                # Below the floor: retry (up to 3 attempts total).
                _total_words = sum(len(m["text"].split())
                                   for m in clean)
                _target_words = max(60, int(duration_s * 2.7))
                if _total_words < _target_words:
                    raise ValueError(
                        f"too few words: {_total_words} < "
                        f"{_target_words} for {duration_s}s")
                script["messages"] = clean
                script["scenes"] = [
                    {"narration": m["text"],
                     "image_prompt": f"chat message from {m['sender']}",
                     "emphasis": [], "transition": "pop", "sfx": "pop",
                     "overlay": ""} for m in clean]
                log(f"Chat script OK: {len(clean)} messages, "
                    f"title: {script.get('title','')[:80]}")
                return script
            except Exception as e:
                log(f"Chat script attempt {attempt+1} failed: {e}. Retrying...")
                time.sleep(3)
        # FAIL LOUDLY: a failed script = a failed run, never a stub
        # video. (A stub chat script would ship a fake conversation.)
        raise RuntimeError(
            "Groq chat script failed 3x — aborting run (no stub video).")
    # POV raw-footage profiles (It Happened To Me) use the
    # relationship spec — defined here so both the shorts and the
    # long-form branches (and the shared parse loop below) see it.
    # The Forgotten Version uses its own FV spec (same two-part hook
    # + Part 1 pill + bottom caption, no narrator/phone/chat).
    pov = bool(prof.get("pov_style"))
    fv_pov = bool(prof.get("pov_hook"))
    diagram = bool(prof.get("diagram_style"))
    if kind == "shorts":
        # Per-profile sizing: most Shorts are ~30s / 165 wpm / 7 scenes.
        # "It Happened To Me" is 45-60s, ~110-130 words, 9-11 scenes.
        # WORD CEILING (Dec 9, run 48347996514): a 30s WIO request
        # rendered 37.5s — the old ceiling was 3.2 words/s (96 words),
        # which TTS reads in ~37s. 2.9 words/s keeps the script inside
        # the 36s hard ceiling even before the voice fit, and the voice
        # fit below makes the final video land on the requested length.
        max_words = int(duration_s * SHORTS_MAX_WORDS_PER_SEC)
        words = min(
            max(60, int(duration_s / 60 * prof.get("wpm", 165))),
            max_words)
        nscenes = prof.get("n_scenes", 7)
        twist_note = (' Mark the big-twist scene with "twist": true '
                      'in its JSON (exactly one scene).'
                      if prof.get("twist_flag") else "")
        # POV raw-footage profiles (It Happened To Me) use the
        # relationship spec — two-part hook, caption, Part 1 marker,
        # narrator gender, evidence chat + per-scene phone flag.
        # The Forgotten Version uses the FV spec (two-part hook,
        # caption, Part 1 marker, no narrator/phone/chat).
        spec = (FV_JSON_SPEC if fv_pov else
                REL_JSON_SPEC if pov else
                LL_JSON_SPEC if diagram else SCRIPT_JSON_SPEC)
        narrator_note = (' Pick "narrator" male or female to fit the '
                         'story (who is "I"?). Set "phone": true ONLY '
                         'on scenes where the phone DOES something: '
                         'the narrator records on it, looks at it for '
                         'evidence, or a call comes in (then '
                         '"phone_mode": "call", "caller": name); pure '
                         'action scenes get "phone": false.'
                         if pov else "")
        hook_note = (f" {HOOK_FORMULA}" if (pov or fv_pov) else "")
        user = (f"Topic: {topic}\nTarget: a {duration_s}s vertical Short, "
                f"about {words} spoken words total (NEVER more than "
                f"{max_words} words — longer scripts make the video run "
                f"over {duration_s}s and FAIL), {nscenes} scenes. "
                f"First scene narration MUST be the hook line. Every "
                f"scene ends with a mini-hook (open loop / question / "
                f"twist) carrying the viewer to the next scene, and one "
                f"scene mid-video holds the big reveal.{twist_note}"
                f"{narrator_note}{hook_note} "
                f"Last scene's NARRATION must speak the debate question "
                f"+ tease aloud (voice) — never text-only; the video "
                f"must never end in silence.\n"
                + spec)
        # 8000 (was 4000): gpt-oss-120b is a reasoning model — its
        # chain-of-thought eats the output budget, and a 10-scene
        # relationship script (long image_prompts) needs ~1500-2500
        # tokens of JSON alone. At 4000 the model hit "max completion
        # tokens reached before generating a valid document" 3x
        # (2026-12-08). 8000 leaves room for reasoning + full JSON.
        max_tokens = 8000
    else:
        words = max(900, int(duration_s / 60 * 150))
        nscenes = prof.get("longform_n_scenes", 12)
        # POV profiles (It Happened To Me) use the relationship spec
        # in long-form too — two-part hook, caption, Part 1 marker,
        # narrator gender, evidence chat + per-scene phone flag.
        # The Forgotten Version uses the FV spec in long-form too.
        spec = (FV_JSON_SPEC if fv_pov else
                REL_JSON_SPEC if pov else
                LL_JSON_SPEC if diagram else SCRIPT_JSON_SPEC)
        structure = prof.get("longform_structure") or (
            "Follow the hook -> tease proof early -> 'wait for it' "
            "middle -> payoff at end structure. Put 2-3 on-screen text "
            "overlays (dates/sources) in the 'overlay' field of the "
            "matching scenes.")
        narrator_note_lf = (' Pick "narrator" male or female to fit '
                            'the story (who is "I"?). Set "phone": true '
                            'ONLY on scenes where the phone DOES '
                            'something: the narrator records on it, '
                            'looks at it for evidence, or a call comes '
                            'in (then "phone_mode": "call", "caller": '
                            'name); pure action scenes get "phone": '
                            'false.' if pov else "")
        user = (f"Topic: {topic}\nTarget: a {duration_s}s long-form "
                f"video, about {words} spoken words total, {nscenes} "
                f"scenes. {HOOK_FORMULA} {structure}{narrator_note_lf} "
                f"The visuals must follow the story: EVERY element "
                f"mentioned in a scene's narration must appear in that "
                f"scene's image_prompt. Last scene's NARRATION must "
                f"speak the debate question + tease aloud (voice) — "
                f"never text-only; the video must never end in "
                f"silence.\n" + spec)
        max_tokens = 12000
    last_err = None
    for attempt in range(3):
        try:
            raw = groq_chat(prof["system_prompt"], user,
                            max_tokens=max_tokens, temp=0.8)
            try:
                script = _extract_json(raw)
            except Exception:
                # truncated / malformed JSON — one repair pass
                script = _repair_json(raw, prof["system_prompt"])
            if not script.get("scenes"):
                raise ValueError("empty scenes")
            if fv_pov:
                # Normalize the Forgotten Version POV fields so the
                # render never crashes on a missing/odd value from
                # the model. No narrator, no phone, no chat messages
                # — mythology, not a relationship story.
                script["part"] = str(script.get("part") or "Part 1")[:20]
                ht = str(script.get("hook_top") or "").strip()
                hb = str(script.get("hook_bottom") or "").strip()
                if not ht and not hb:
                    ttl = str(script.get("title") or
                              script.get("hook_line") or "")
                    half = max(1, len(ttl) // 2)
                    ht, hb = ttl[:half].strip(), ttl[half:].strip()
                script["hook_top"] = ht.upper()[:120]
                script["hook_bottom"] = hb.upper()[:120]
                script["caption"] = str(script.get("caption") or
                                        script.get("quote") or "")[:200]
                # The pill label changes per video (Sealed Folklore /
                # The Lost Text / Irish History / ...) — the script
                # picks it; the profile default is the fallback.
                script["pill"] = str(script.get("pill") or "")[:40]
            if pov:
                # Normalize the POV raw-footage fields so the render
                # never crashes on a missing/odd value from the model.
                nar = str(script.get("narrator") or "").strip().lower()
                script["narrator"] = ("male" if nar == "male"
                                      else "female")
                script["part"] = str(script.get("part") or "Part 1")[:20]
                ht = str(script.get("hook_top") or "").strip()
                hb = str(script.get("hook_bottom") or "").strip()
                if not ht and not hb:
                    # fall back to the title / hook line, split in two
                    ttl = str(script.get("title") or
                              script.get("hook_line") or "")
                    half = max(1, len(ttl) // 2)
                    ht, hb = ttl[:half].strip(), ttl[half:].strip()
                script["hook_top"] = ht.upper()[:120]
                script["hook_bottom"] = hb.upper()[:120]
                # "caption" is the field name (user corrected this
                # twice — it is a caption, NOT a "quote"). Accept an
                # old "quote" key if the model still returns one.
                script["caption"] = str(script.get("caption") or
                                        script.get("quote") or "")[:200]
                script.pop("quote", None)
                cm = [m for m in (script.get("chat_messages") or [])
                      if isinstance(m, dict)
                      and (m.get("text") or "").strip()][:4]
                script["chat_messages"] = [
                    {"sender": str(m.get("sender") or "MOM")[:12],
                     "text": str(m.get("text") or "").strip()[:90]}
                    for m in cm]
                # phone flag: bool per scene; the render shows the phone
                # overlay ONLY on flagged scenes (phone does a job there:
                # records, shows evidence, or receives a call).
                for sc in script["scenes"]:
                    sc["phone"] = bool(sc.get("phone"))
                    sc["phone_mode"] = ("call" if str(
                        sc.get("phone_mode") or "").strip().lower()
                        == "call" else "chat")
                    sc["caller"] = str(sc.get("caller") or "")[:20]
            # WORD-COUNT CEILING (Dec 9, user: match the Shorts niche
            # length): a 30s WIO request came back ~147 words = 54.5s
            # video. The floor is duration_s*2.7; the ceiling is
            # duration_s*2.9 (hard: the 30s live failure was a 3.2/s
            # script that rendered 37.5s). Over it: fail loud so the
            # script retries (up to 3x) instead of shipping an
            # overlong video. Chat scripts have their own floor check
            # above; long-form has no ceiling (it is meant to run long).
            if kind == "shorts" and not prof.get("chat"):
                _total_w = sum(
                    len(str(sc.get("narration", "")).split())
                    for sc in script.get("scenes", []))
                _max_w = int(duration_s * SHORTS_MAX_WORDS_PER_SEC)
                if _total_w > _max_w:
                    raise ValueError(
                        f"too many words: {_total_w} > {_max_w} "
                        f"for {duration_s}s")
            log(f"Script OK: {len(script['scenes'])} scenes, "
                f"title: {script.get('title','')[:80]}")
            return script
        except Exception as e:
            last_err = e
            log(f"Script attempt {attempt+1} failed: {e}. Retrying...")
            time.sleep(3)
    # FAIL LOUDLY: a failed script = a failed run, never a stub video.
    # (The old fallback built a 1-scene script from the topic line —
    # the 2026-12-08 relationship run shipped a 7.7s video of just
    # the hook because of it. A failed run produces NO artifact;
    # a stub video could be uploaded by mistake.)
    raise RuntimeError(
        f"Groq script failed 3x ({last_err}) — aborting run "
        "(no stub video).")

# ============================================================
# VOICEOVER — Edge TTS with SSML (pitch, rate, pauses) + timings
# Rules encoded: hook louder (+2-3dB, pitch up/down, never flat);
# voice NEVER starts at t=0 (0.25s music bed first, 80ms fade-in);
# fade out last 0.3s; inter-sentence pauses ~0.15s (SSML breaks).
# ============================================================
def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]

def _edge_voice(prof, script):
    """Edge TTS voice for this script's narrator. POV profiles
    (It Happened To Me) vary the narrator by story — male stories
    get the male Edge voice, female stories the female one. Other
    profiles have no voice_male key, so they always use prof["voice"].
    """
    if (script or {}).get("narrator") == "male" and prof.get("voice_male"):
        return prof["voice_male"]
    return prof["voice"]


def build_ssml(script, prof):
    voice = _edge_voice(prof, script)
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
                w = _synth_once(sx.escape(nar), _edge_voice(prof, script), chunk)
                if w and os.path.exists(chunk) and os.path.getsize(chunk) > 0:
                    ok = True
                    break
            except Exception as e:
                log(f"Scene {i} attempt {attempt+1} failed: {e}")
            time.sleep(3)
        if not ok:
            # NO MISSING SCENES (Dec 9 audit): never concat a partial
            # voice. Return no words so synth_voice moves on to the
            # next engine (Kokoro/gTTS) with the COMPLETE script.
            log(f"Scene {i}: could not synthesize after 3 attempts — "
                "abandoning this per-scene pass (no partial voice).")
            return []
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
            # Absolute paths (same concat-dir double-join fix as
            # Deepgram): ffmpeg resolves relative entries against the
            # list file's own directory.
            f.write(f"file '{os.path.abspath(p)}'\n")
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
    # gTTS rejects very long text — chunk at sentence boundaries
    # (<=4000 chars each) and concat. Shorts never hit this.
    chunks = []
    cur = ""
    for sent in split_sentences(plain):
        if cur and len(cur) + len(sent) + 1 > 4000:
            chunks.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
    if cur:
        chunks.append(cur)
    if len(chunks) == 1:
        tts = gTTS(text=chunks[0], lang="en", slow=False)
        tts.save(out_mp3)
    else:
        import subprocess
        tmpdir = os.path.join(os.path.dirname(out_mp3), "gtts_chunks")
        os.makedirs(tmpdir, exist_ok=True)
        parts = []
        for ci, ch in enumerate(chunks):
            p = os.path.join(tmpdir, f"chunk_{ci:02d}.mp3")
            gTTS(text=ch, lang="en", slow=False).save(p)
            parts.append(p)
        lst = os.path.join(tmpdir, "concat.txt")
        with open(lst, "w") as f:
            for p in parts:
                # Absolute paths (same concat-dir double-join fix).
                f.write(f"file '{os.path.abspath(p)}'\n")
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat",
                            "-safe", "0", "-i", lst, "-c", "copy", out_mp3])
        if r.returncode != 0:
            raise RuntimeError("gTTS chunk concat failed")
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

DEEPGRAM_HOOK_SPEED = 1.08   # hook: fast + loud (user, Dec 9)
DEEPGRAM_HOOK_GAIN_DB = 3.0  # +3 dB: hook clearly louder than the rest
DEEPGRAM_TWIST_SPEED = 0.92  # twist: slower, heavier delivery
DEEPGRAM_LAST_SPEED = 1.05   # debate/tease: slightly faster
DEEPGRAM_MIN_MEAN_DB = -25.0    # below this the voice is too quiet
DEEPGRAM_TARGET_MEAN_DB = -19.0  # fallback volume target
DEEPGRAM_TARGET_I = -17.0        # loudnorm integrated target (LUFS)


def _deepgram_scene_energy(i, sc, n_scenes):
    """Per-scene voice energy for Deepgram (Problem A, Dec 9 brief):
    the Aura-2 voice sounded robotic because every scene was delivered
    at one flat tempo. Hook = 1.08x + 3 dB (fast, loud), twist = 0.92x
    (slow, weight), last scene = 1.05x (debate/tease energy), every
    other scene = base 1.0x. Returns (speed, gain_db). Applied with
    ffmpeg atempo + volume in _synth_deepgram — the Deepgram model and
    API call stay exactly the same."""
    if i == 0:
        return DEEPGRAM_HOOK_SPEED, DEEPGRAM_HOOK_GAIN_DB
    if sc.get("twist"):
        return DEEPGRAM_TWIST_SPEED, 0.0
    if n_scenes > 0 and i == n_scenes - 1:
        return DEEPGRAM_LAST_SPEED, 0.0
    return 1.0, 0.0


def _audio_mean_db(path):
    """Mean volume of an audio file (dB) via ffmpeg volumedetect —
    used to verify the Deepgram energy fix objectively: the overall
    mean must stay >= -25 dB and the hook must be louder than the
    rest. Returns None if the measurement is unavailable."""
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", path, "-af",
             "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr or "")
        return float(m.group(1)) if m else None
    except Exception:
        return None


def _synth_deepgram(script, prof, out_mp3):
    """PRIMARY voiceover: Deepgram Aura-2 TTS (API, natural human-like
    voice — user, Dec 9: 'Best Audio Krna ji natural lge suit kre niche
    ke sath humanly touch ho emotion ho'). Per-scene calls so word
    timings are exact per scene and the voice carries the scene's
    emotion. Uses DEEPGRAM_API_KEY env (GitHub Secret). Voice comes
    from the profile ('deepgram_voice', e.g. aura-2-zeus-en for WIO).
    Raises RuntimeError if the key is missing or ANY non-empty scene
    fails after a retry — the dispatcher then falls back to Edge ->
    Kokoro -> gTTS so no narration scene is ever missing.
    Returns (words, dur) with even-spaced per-scene word timings."""
    import requests
    key = os.environ.get("DEEPGRAM_API_KEY", "").strip()
    if not key:
        raise RuntimeError("DEEPGRAM_API_KEY not set")
    voice = prof.get("deepgram_voice", "aura-2-zeus-en")
    tmpdir = os.path.join(os.path.dirname(out_mp3), "deepgram_chunks")
    os.makedirs(tmpdir, exist_ok=True)
    all_words, parts = [], []
    scene_db = []
    offset = 0.0
    scenes = script.get("scenes") or []
    for i, sc in enumerate(scenes):
        nar = (sc.get("narration") or "").strip()
        if not nar:
            continue
        chunk = os.path.join(tmpdir, f"scene_{i:02d}.mp3")
        _ok_scene = False
        for _attempt in range(2):
            try:
                r = requests.post(
                    "https://api.deepgram.com/v1/speak",
                    params={"model": voice, "encoding": "mp3"},
                    headers={"Authorization": f"Token {key}",
                             "Content-Type": "application/json"},
                    json={"text": nar}, timeout=60)
                if r.status_code != 200 or len(r.content) < 1000:
                    log(f"Deepgram scene {i}: HTTP {r.status_code} "
                        f"({str(r.text)[:80]}) "
                        f"(attempt {_attempt + 1}/2)")
                    continue
                open(chunk, "wb").write(r.content)
                _ok_scene = True
                break
            except Exception as e:
                log(f"Deepgram scene {i} failed ({str(e)[:100]}) "
                    f"(attempt {_attempt + 1}/2)")
        # NO MISSING SCENES (Dec 9 audit): a scene that fails after a
        # retry must NOT be silently dropped — that shipped a video
        # with missing narration. Fail the whole Deepgram pass so the
        # dispatcher falls back to Edge/Kokoro/gTTS with EVERY scene.
        if not _ok_scene:
            raise RuntimeError(
                f"Deepgram scene {i} failed after retry — refusing to "
                f"ship a voice with a missing scene")
        # PER-SCENE ENERGY (Problem A): apply atempo + volume with
        # ffmpeg so the delivery is not flat. Every scene is normalised
        # to the same PCM format first, so the final concat stays clean
        # (no sample-rate jumps, no clicks at the joins).
        _sp, _gain = _deepgram_scene_energy(i, sc, len(scenes))
        _adj = os.path.join(tmpdir, f"scene_{i:02d}_energy.wav")
        _rc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", chunk,
             "-filter:a", f"atempo={_sp:.3f},volume={_gain:.1f}dB",
             "-ar", "24000", "-ac", "1", _adj],
            capture_output=True)
        if (_rc.returncode == 0 and os.path.exists(_adj)
                and os.path.getsize(_adj) > 0):
            chunk = _adj
            log(f"Deepgram scene {i}: energy {_sp:.2f}x "
                f"{_gain:+.1f} dB")
        else:
            log(f"Deepgram scene {i}: energy filter failed "
                f"(rc={_rc.returncode}) — raw voice kept")
        d = ffprobe_duration(chunk)
        if not d or d <= 0:
            raise RuntimeError(
                f"Deepgram scene {i} produced no measurable audio — "
                f"refusing to ship a voice with a missing scene")
        _db = _audio_mean_db(chunk)
        if _db is not None:
            scene_db.append((i, _db))
        toks = nar.split()
        per = d / max(len(toks), 1)
        for j, tok in enumerate(toks):
            all_words.append({"text": tok, "start": offset + j * per,
                              "end": offset + (j + 1) * per})
        parts.append(chunk)
        offset += d
    if not parts:
        raise RuntimeError("Deepgram produced no audio at all")
    if scene_db:
        _all_db = [db for _i, db in scene_db]
        _mean_db = sum(_all_db) / len(_all_db)
        _hook_db = scene_db[0][1]
        _rest_db = [db for i, db in scene_db if i != 0]
        _rest_mean = (sum(_rest_db) / len(_rest_db)
                      if _rest_db else _hook_db)
        log(f"Deepgram energy check: mean {_mean_db:.1f} dB, "
            f"hook {_hook_db:.1f} dB vs rest {_rest_mean:.1f} dB")
        if _rest_db and _hook_db <= _rest_mean:
            log("WARNING: hook is not louder than the rest of the "
                "voice — check the per-scene energy filter.")
    lst = os.path.join(tmpdir, "concat.txt")
    with open(lst, "w") as f:
        for p in parts:
            # ABSOLUTE paths: ffmpeg resolves concat-list entries
            # relative to the LIST's own directory. A relative path
            # was therefore joined twice on the live Christmas run
            # (mqbot/audio/deepgram_chunks/mqbot/audio/deepgram_chunks/
            # scene_00_energy.wav -> "Error opening input file").
            f.write(f"file '{os.path.abspath(p)}'\n")
    # The per-scene energy files are WAV/PCM, so re-encode to MP3
    # (a plain -c copy into .mp3 is invalid and used to throw away the
    # first concat attempt on every run).
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat",
                        "-safe", "0", "-i", lst, "-ar", "24000",
                        "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                        out_mp3])
    if r.returncode != 0:
        inputs = "".join(f' -i "{p}"' for p in parts)
        filt = "".join(f"[{i}:a]" for i in range(len(parts)))
        r2 = run(f'ffmpeg -y -v error {inputs} -filter_complex '
                 f'"{filt}concat=n={len(parts)}:v=0:a=1[a]" -map "[a]" '
                 f'"{out_mp3}"', check=False)
        if r2.returncode != 0:
            raise RuntimeError("Deepgram concat failed")
    # Aura-2 often returns a quiet master (the live run warned "mean
    # below -25 dB — voice too quiet"). Lift the finished voice bed
    # ONCE to a normal speech level; the per-scene hook/twist
    # contrast is preserved because every scene is boosted equally.
    _voice_db = _audio_mean_db(out_mp3)
    if _voice_db is not None and _voice_db < DEEPGRAM_MIN_MEAN_DB:
        _norm = out_mp3 + ".norm.mp3"
        # loudnorm fixes any input level (a capped volume gain could
        # still leave a very quiet master below -25 dB); fall back to
        # a measured volume lift if loudnorm is unavailable.
        _nr = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", out_mp3,
             "-filter:a", f"loudnorm=I={DEEPGRAM_TARGET_I}:TP=-1.5:"
             f"LRA=11", "-ar", "24000", "-ac", "1",
             "-c:a", "libmp3lame", "-b:a", "192k", _norm],
            capture_output=True)
        if (_nr.returncode != 0 or not os.path.exists(_norm)
                or os.path.getsize(_norm) == 0):
            _gain = min(DEEPGRAM_TARGET_MEAN_DB - _voice_db, 24.0)
            _nr = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", out_mp3,
                 "-filter:a", f"volume={_gain:.1f}dB,"
                 f"alimiter=limit=0.95", "-ar", "24000", "-ac", "1",
                 "-c:a", "libmp3lame", "-b:a", "192k", _norm],
                capture_output=True)
        if (_nr.returncode == 0 and os.path.exists(_norm)
                and os.path.getsize(_norm) > 0):
            os.replace(_norm, out_mp3)
            _voice_db = _audio_mean_db(out_mp3) or _voice_db
            log(f"Deepgram voice normalised "
                f"(mean -> {_voice_db:.1f} dB)")
        else:
            log("Deepgram voice lift skipped (normalise encode failed)")
    if _voice_db is not None and _voice_db < DEEPGRAM_MIN_MEAN_DB:
        log(f"WARNING: Deepgram voice mean still below "
            f"{DEEPGRAM_MIN_MEAN_DB:.0f} dB ({_voice_db:.1f} dB)")
    dur = ffprobe_duration(out_mp3)
    log(f"Deepgram voice OK ({voice}): {len(all_words)} words, "
        f"{dur:.1f}s ({len(parts)} scenes)")
    return all_words, dur

def _synth_kokoro(script, prof, out_mp3):
    """Middle fallback: Kokoro neural TTS (local model, no API key, no
    IP block — runs on Colab's CPU, so it works when Edge TTS is blocked
    from Colab). Voice comes from the profile ('kokoro_voice', default
    'am_adam'): 'It Happened To Me' uses af_bella (verified real
    Kokoro-82M American English voice, female, grade A-) for warm,
    expressive, dramatic first-person narration. Word timings estimated
    by even spacing (same as the gTTS fallback when whisper fails).
    Audio is written as WAV to out_mp3 — ffmpeg/ffprobe sniff the format
    from content, so the .mp3 path is fine."""
    from kokoro import KPipeline
    import numpy as np
    import wave
    plain = " ".join(s.get("narration", "") for s in script["scenes"])
    if not plain.strip():
        return [], 0.0
    # Narrator-aware voice (POV profiles): the script's "narrator"
    # picks male (kokoro_voice_male, e.g. am_adam) or female
    # (kokoro_voice, e.g. af_bella). Other profiles have no male key
    # and always use kokoro_voice. Default narrator is female.
    if (script or {}).get("narrator") == "male" and prof.get(
            "kokoro_voice_male"):
        voice = prof["kokoro_voice_male"]
    else:
        voice = prof.get("kokoro_voice", "am_adam")
    log(f"Kokoro voice: {voice} "
        f"(narrator: {(script or {}).get('narrator', 'female')})")
    speed = prof.get("kokoro_speed", 1.0)
    pipeline = KPipeline(lang_code='a')
    try:
        gen = pipeline(plain, voice=voice, speed=speed)
    except TypeError:
        gen = pipeline(plain, voice=voice)
    chunks = []
    for _gs, _ps, audio in gen:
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

def _synth_kokoro_per_scene(script, prof, out_mp3):
    """Long-form voice: synthesize EACH scene separately with Kokoro
    (one small call per scene, ~30s of audio each) and concat — a
    10-minute narration as one Kokoro call is slow and a single
    failure would kill the whole voice. Per-scene calls bound the
    failure to one scene and give exact per-scene word timings.
    Raises if ANY non-empty scene still fails after a retry (never a
    partial voice). Returns (words, dur)."""
    from kokoro import KPipeline
    import numpy as np
    import wave
    import subprocess
    if (script or {}).get("narrator") == "male" and prof.get(
            "kokoro_voice_male"):
        voice = prof["kokoro_voice_male"]
    else:
        voice = prof.get("kokoro_voice", "am_adam")
    speed = prof.get("kokoro_speed", 1.0)
    pipeline = KPipeline(lang_code='a')
    tmpdir = os.path.join(os.path.dirname(out_mp3), "kokoro_chunks")
    os.makedirs(tmpdir, exist_ok=True)
    sr = 24000
    all_words, parts = [], []
    offset = 0.0
    for i, sc in enumerate(script.get("scenes") or []):
        nar = (sc.get("narration") or "").strip()
        if not nar:
            continue
        # PER-SCENE ENERGY (user, Dec 9: voiceover monotonous/robotic,
        # clearly AI audio): the voice must change energy per scene —
        # hook FAST (excited), twist SLOW (weight), last scene FAST
        # (debate/tease energy). A flat speed is what makes Kokoro sound
        # robotic. Base speed comes from the profile (WIO 1.15, FV 0.95).
        _sp = speed
        if i == 0:
            _sp = speed * 1.08
        elif sc.get("twist"):
            _sp = speed * 0.92
        elif i == len(script.get("scenes") or []) - 1:
            _sp = speed * 1.05
        chunk = os.path.join(tmpdir, f"scene_{i:02d}.wav")
        audio = None
        for _attempt in range(2):
            try:
                try:
                    gen = pipeline(nar, voice=voice, speed=_sp)
                except TypeError:
                    gen = pipeline(nar, voice=voice)
                chunks = []
                for _gs, _ps, au in gen:
                    if au is None:
                        continue
                    arr = au.cpu().numpy() if hasattr(au, "cpu") \
                        else np.asarray(au)
                    if len(arr):
                        chunks.append(np.asarray(arr, dtype=np.float32))
                if chunks:
                    audio = np.concatenate(chunks)
            except Exception as e:
                log(f"Kokoro per-scene: scene {i} failed "
                    f"(attempt {_attempt + 1}/2): {str(e)[:100]}")
            if audio is not None and len(audio):
                break
        if audio is None or len(audio) == 0:
            # NO MISSING SCENES (Dec 9 audit): raise so the caller
            # falls back to another engine with EVERY scene instead
            # of shipping a short/missing narration.
            raise RuntimeError(
                f"Kokoro per-scene: scene {i} produced no audio after "
                f"retry — refusing a partial voice")
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
        with wave.open(chunk, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm.tobytes())
        d = len(audio) / sr
        toks = nar.split()
        per = d / max(len(toks), 1)
        for j, tok in enumerate(toks):
            all_words.append({"text": tok, "start": offset + j * per,
                              "end": offset + (j + 1) * per})
        parts.append(chunk)
        offset += d
    if not parts:
        raise RuntimeError("Kokoro per-scene produced no audio at all")
    lst = os.path.join(tmpdir, "concat.txt")
    with open(lst, "w") as f:
        for p in parts:
            # Absolute paths (same concat-dir double-join fix as
            # Deepgram): ffmpeg resolves relative entries against the
            # list file's own directory.
            f.write(f"file '{os.path.abspath(p)}'\n")
    # Kokoro WAV/PCM chunks must be encoded to MP3 (not -c copy).
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat",
                        "-safe", "0", "-i", lst, "-ar", "24000",
                        "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                        out_mp3])
    if r.returncode != 0:
        # re-encode concat (slower, but always valid)
        inputs = "".join(f' -i "{p}"' for p in parts)
        filt = "".join(f"[{i}:a]" for i in range(len(parts)))
        r2 = run(f'ffmpeg -y -v error {inputs} -filter_complex '
                 f'"{filt}concat=n={len(parts)}:v=0:a=1[a]" -map "[a]" '
                 f'"{out_mp3}"', check=False)
        if r2.returncode != 0:
            raise RuntimeError("Kokoro per-scene concat failed")
    dur = ffprobe_duration(out_mp3)
    log(f"Kokoro per-scene voice OK: {len(all_words)} words, "
        f"{dur:.1f}s ({len(parts)} scenes)")
    return all_words, dur

def _synth_chat_kokoro(script, prof, out_mp3):
    """Chat voiceover: each message spoken in its sender's Kokoro voice.
    Messages are joined with a 0.35s 'typing' silence gap (the render
    shows a typing indicator in that gap). Word timings are even-spaced
    per message, gaps included. Raises RuntimeError if any message
    produces no audio after a default-voice retry — the caller then
    falls back to gTTS (single voice) so the video still has voice."""
    from kokoro import KPipeline
    import numpy as np
    import wave
    msgs = script.get("messages") or []
    if not msgs:
        raise RuntimeError("no chat messages to voice")
    pipeline = KPipeline(lang_code='a')
    sr = 24000
    GAP = 0.35
    parts, words = [], []
    t = 0.0
    for mi, m in enumerate(msgs):
        sender = _chat_sender(m.get("sender"))
        char = CHAT_CHARACTERS[sender]
        text = (m.get("text") or "").strip()
        if not text:
            continue
        if mi > 0:
            parts.append(np.zeros(int(GAP * sr), dtype=np.float32))
            t += GAP
        audio = None
        for voice_try in (char["voice"], CHAT_DEFAULT_VOICE):
            try:
                try:
                    gen = pipeline(text, voice=voice_try,
                                   speed=char.get("speed", 1.0))
                except TypeError:
                    gen = pipeline(text, voice=voice_try)
                chunks = []
                for _gs, _ps, au in gen:
                    if au is None:
                        continue
                    arr = au.cpu().numpy() if hasattr(au, "cpu") \
                        else np.asarray(au)
                    if len(arr):
                        chunks.append(np.asarray(arr, dtype=np.float32))
                if chunks:
                    audio = np.concatenate(chunks)
                    break
            except Exception as e:
                log(f"Chat voice: {voice_try} failed for {sender} "
                    f"({str(e)[:120]})")
        if audio is None or len(audio) == 0:
            raise RuntimeError(f"Kokoro produced no audio for message "
                               f"{mi} ({sender})")
        dur = len(audio) / sr
        parts.append(audio)
        toks = text.split()
        per = dur / max(len(toks), 1)
        for i, tok in enumerate(toks):
            words.append({"text": tok, "start": t + i * per,
                          "end": t + (i + 1) * per})
        t += dur
    if not words:
        raise RuntimeError("Kokoro produced no chat audio at all")
    data = np.concatenate(parts)
    dur = len(data) / sr
    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(out_mp3, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return words, dur

def synth_voice(script, prof, out_mp3):
    if prof.get("chat"):
        # Chat: per-character Kokoro voices first; if that fails, gTTS
        # reads the whole conversation in one voice (still a full video).
        try:
            words, dur = _synth_chat_kokoro(script, prof, out_mp3)
            if words:
                log(f"Chat voice OK: {len(words)} words, {dur:.1f}s, "
                    f"per-character Kokoro")
                return words, dur
        except Exception as e:
            log(f"Chat Kokoro failed ({e}) — gTTS single-voice fallback...")
        words, dur = _synth_gtts(script, prof, out_mp3)
        if not words:
            raise RuntimeError(
                "All chat voice engines failed (Kokoro + gTTS). "
                "Wait 2-3 minutes and re-run Part 1 only.")
        log(f"Chat voice OK (gTTS fallback): {len(words)} words, "
            f"{dur:.1f}s")
        return words, dur
    if prof.get("_long_form"):
        # Long-form: Kokoro per-scene FIRST — Edge TTS is IP-blocked
        # from GitHub runners (proven) and a 10-minute SSML is
        # fragile; Kokoro is local, proven on the runner, and
        # per-scene calls bound any failure to one scene. If it
        # fails, the standard chain below still runs.
        try:
            words, dur = _synth_kokoro_per_scene(script, prof, out_mp3)
            if words:
                log(f"Voice OK (long-form Kokoro per-scene): "
                    f"{len(words)} words, {dur:.1f}s")
                return words, dur
        except Exception as e:
            log(f"Long-form Kokoro per-scene failed ({e}) — "
                "falling back to the standard chain...")
    ssml, scene_word_counts = build_ssml(script, prof)
    words = []
    # 0) Deepgram Aura-2 TTS FIRST (PRIMARY — user, Dec 9: best audio,
    #    natural, suits the niche, human touch, emotion). Natural
    #    human-like voice, per-scene. Needs DEEPGRAM_API_KEY (GitHub
    #    Secret, $200 free credit). If the key is missing or Deepgram
    #    fails, fall through to Edge -> Kokoro -> gTTS.
    if os.environ.get("DEEPGRAM_API_KEY", "").strip():
        try:
            words, _dg_dur = _synth_deepgram(script, prof, out_mp3)
            if words:
                log(f"Voice OK (Deepgram Aura-2): {len(words)} words, "
                    f"{_dg_dur:.1f}s")
                return words, _dg_dur
        except Exception as e:
            log(f"Deepgram voice failed ({str(e)[:120]}) — "
                "falling back to Edge/Kokoro...")
            words = []
    # 1) Full SSML, up to 3 attempts (Edge TTS is unofficial and can 403
    #    from Colab IPs — a retry often works).
    for attempt in range(3):
        try:
            words = _synth_once(ssml, _edge_voice(prof, script), out_mp3)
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
                words = _synth_once(sx.escape(plain), _edge_voice(prof, script), out_mp3)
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
    # 4) Kokoro neural TTS, PER-SCENE (local model, no IP block —
    #    usually works when Edge is blocked from Colab). Per-scene (not
    #    one flat call) so the voice changes energy per scene — hook fast,
    #    twist slow — instead of sounding robotic and monotonous (user,
    #    Dec 9: voiceover robotic, clearly AI audio). Per-scene also gives
    #    exact per-scene word timings for captions and shot timing.
    fallback_dur = None
    if not words:
        log("Edge TTS fully blocked — trying Kokoro per-scene voice...")
        try:
            words, fallback_dur = _synth_kokoro_per_scene(script, prof, out_mp3)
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
            "All voice engines failed (Deepgram + Edge TTS + Kokoro + "
            "gTTS). Wait 2-3 minutes and re-run Part 1 only — do NOT "
            "re-run SETUP.")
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


def _atempo_filter(factor):
    """ffmpeg atempo chain for any speed factor. atempo accepts
    0.5-2.0 per instance, so split larger factors into a chain."""
    f = max(0.5, float(factor))
    parts = []
    while f > 2.0:
        parts.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        parts.append("atempo=0.5")
        f /= 0.5
    parts.append(f"atempo={f:.4f}")
    return ",".join(parts)


def fit_voice_to_duration(raw_mp3, prof, requested_dur, words,
                          label="voice"):
    """HARD DURATION CEILING (Dec 9, run 48347996514: 37.5s video for
    a 30s request). If the synthesized voice is longer than the
    requested video can hold (request - loop-back - lead-in - margin),
    speed it up with atempo and scale every word timing by the same
    factor. The final rendered Short therefore lands ON the requested
    length, and can never exceed the 120% gate.

    Returns (raw_mp3, words, new_dur, factor). Raises LOUDLY if the
    voice would need more than VOICE_MAX_ATEMPO — a chipmunk voice is
    not an acceptable ship, so the run fails with the root cause
    instead of silently shipping an overlong video."""
    try:
        req = float(requested_dur or 0)
    except (TypeError, ValueError):
        req = 0.0
    cur = ffprobe_duration(raw_mp3)
    if req <= 2.0 or cur <= 0:
        return raw_mp3, words, cur, 1.0
    tail = (SHORTS_LOOP_TAIL_S
            if (prof.get("kind") == "shorts"
                and not prof.get("chat")
                and prof.get("seamless_loop", True)) else 0.0)
    target = req - tail - VOICE_LEAD_IN_S - VOICE_FIT_MARGIN_S
    if target <= 1.0:
        return raw_mp3, words, cur, 1.0
    if cur <= target + 0.05:
        log(f"{label}: {cur:.1f}s fits {req:.1f}s "
            f"(target <= {target:.1f}s) — no tempo change.")
        return raw_mp3, words, cur, 1.0
    factor = cur / target
    if factor > VOICE_MAX_ATEMPO:
        raise RuntimeError(
            f"DURATION CEILING FAILED: {label} is {cur:.1f}s but a "
            f"{req:.1f}s request allows at most {target:.1f}s "
            f"(would need {factor:.2f}x atempo, cap "
            f"{VOICE_MAX_ATEMPO:.2f}x). The script word cap failed — "
            f"refusing to speed the voice into chipmunk territory or "
            f"ship an overlong video.")
    fitted = raw_mp3 + ".fit.mp3"
    r = run(f'ffmpeg -y -v error -i "{raw_mp3}" -af '
            f'"{_atempo_filter(factor)}" -ar 24000 -ac 1 '
            f'-c:a libmp3lame -b:a 192k "{fitted}"', check=False)
    if r.returncode != 0 or not os.path.exists(fitted):
        raise RuntimeError(
            f"DURATION CEILING FAILED: could not speed {label} "
            f"{cur:.1f}s -> {target:.1f}s (atempo {factor:.2f}x, "
            f"ffmpeg rc={r.returncode}): {(r.stderr or '')[:180]}")
    new_dur = ffprobe_duration(fitted)
    if new_dur <= 0:
        raise RuntimeError(
            f"DURATION CEILING FAILED: fitted {label} has no "
            f"measurable audio")
    inv = 1.0 / factor
    scaled = [{"text": w.get("text", ""),
               "start": float(w.get("start", 0.0)) * inv,
               "end": float(w.get("end", 0.0)) * inv}
              for w in (words or [])]
    os.replace(fitted, raw_mp3)
    log(f"DURATION FIT: {label} {cur:.1f}s -> {new_dur:.1f}s "
        f"({factor:.2f}x atempo) so the {req:.1f}s video (with "
        f"{tail:.2f}s loop-back) stays inside the ceiling.")
    return raw_mp3, scaled, new_dur, factor

# __RUN_PART1__
# ---- RUN PART 1: script + voiceover ----
PROFILE = get_profile(CHANNEL)
# Normalize CHANNEL to the internal key (Dec 9 — Claude: a pretty name like
# "it-happened-to-me" is accepted by get_profile but TOPIC_BANK.get(CHANNEL)
# would silently fall back to the What IF Only bank, and "group-chat-tv"
# was not in the aliases at all). All downstream lookups (TOPIC_BANK,
# used_topics, TOPIC_KEY) must use the internal name.
for _ck, _cv in PROFILES.items():
    if _cv is PROFILE:
        CHANNEL = _ck
        break
# LONG-FORM MODE — same channels, 1 long-form per channel per day max,
# no new account. Triggered by LONG_FORM=1 env (GitHub workflow) or
# DURATION_S >= 180 (notebook / manual). Capped at LONG_FORM_MAX_S
# (600s) for the first test — 12-15 min only after the first 10-min
# test proves the GitHub CPU runtime fits the 90-min job timeout.
LONG_FORM = (os.environ.get("LONG_FORM", "") == "1") or (DURATION_S >= 180)
if LONG_FORM:
    if DURATION_S > LONG_FORM_MAX_S:
        log(f"LONG-FORM: requested {DURATION_S}s exceeds the 10-min "
            f"first-test cap — clamped to {LONG_FORM_MAX_S}s.")
        DURATION_S = LONG_FORM_MAX_S
    PROFILE = dict(PROFILE)
    PROFILE["_long_form"] = True
    PROFILE["kind"] = "longform"
    PROFILE.setdefault("max_shot_s", 12.0)
    PROFILE.setdefault("min_shot_s", 3.0)
    if PROFILE.get("longform_publish_et"):
        PROFILE["publish_et"] = PROFILE["longform_publish_et"]
    log(f"LONG-FORM MODE: {PROFILE['display']} | {DURATION_S}s "
        f"(cap {LONG_FORM_MAX_S}s) | publish {PROFILE['publish_et']} ET")
elif PROFILE["width"] > PROFILE["height"]:
    # SHORTS ARE ALWAYS VERTICAL 1080x1920 (user, Dec 9 — Forgotten
    # Version is the only landscape profile, 1920x1080, because it is
    # a long-form-first channel; but its references are VERTICAL
    # Shorts, so a Short run forces vertical).
    _ow, _oh = PROFILE["width"], PROFILE["height"]
    PROFILE = dict(PROFILE)
    PROFILE["width"], PROFILE["height"] = 1080, 1920
    PROFILE["kind"] = "shorts"
    log(f"SHORTS MODE: forcing vertical 1080x1920 "
        f"(profile was {_ow}x{_oh})")
# Used-topic bucket: Shorts and long-form never repeat each other —
# long-form topics live under "channel:long", Shorts under "channel".
TOPIC_KEY = CHANNEL + (":long" if LONG_FORM else "")
if PROFILE["kind"] == "longform" and DURATION_S < 120:
    print("NOTE: long-form channel with short duration — "
          "set DURATION_S to 480-780 for a full episode.")
if not TOPIC.strip():
    # Auto-pick: Groq researches a fresh topic first (filtered against
    # everything already used); the built-in bank is only a fallback.
    # The pick is recorded immediately so the next run never repeats it.
    TOPIC_USER_PROVIDED = False
    TOPIC = pick_topic_auto(CHANNEL, topic_key=TOPIC_KEY)
else:
    # USER-PROVIDED TOPIC (Dec 9 — user: "topics hum khud daal
    # denge starting me"). The user chose this topic; the bot must
    # NEVER override it with a bank topic and NEVER fail the run on
    # the breakout score. The user is the judge of the topic.
    TOPIC_USER_PROVIDED = True
    print(f"TOPIC (yours): {TOPIC}")
    # Record user-supplied topics too, so research avoids them later.
    try:
        _u = _load_used_topics(CHANNEL)
        _record_used_topic(_u, TOPIC_KEY, TOPIC)
    except Exception as e:
        log(f"WARNING: could not record used topic ({e})")
SCRIPT = generate_script(TOPIC, PROFILE, DURATION_S)
WORDS, RAW_DUR = synth_voice(SCRIPT, PROFILE, OUT + "/audio/voice_raw.mp3")
# HARD DURATION CEILING: speed/scale the voice BEFORE timings, shots,
# captions or render — so every later stage already sees the fitted
# length. (Dec 9: a 37.5s Christmas video failed the 36s gate.)
WORDS, RAW_DUR, _FIT_FACTOR = fit_voice_to_duration(
    OUT + "/audio/voice_raw.mp3", PROFILE, DURATION_S, WORDS)
TIMINGS = scene_timings(SCRIPT, WORDS, RAW_DUR)
HOOK_END = TIMINGS[0][1] if TIMINGS else 3.0
PROC_DUR = process_voice(OUT + "/audio/voice_raw.mp3",
                         OUT + "/audio/voice_proc.wav", HOOK_END)
print(f"PART 1 DONE — script + voice ready ({PROC_DUR:.1f}s).")
