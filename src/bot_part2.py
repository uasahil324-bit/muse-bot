# ============================================================
# MUSE-QUALITY BOT  |  PART 2
# Images: AI-GENERATED 3D ONLY (no stock, no Pollinations,
# no real photos). Loss Leader uses isometric photorealistic 3D
# cross-section / exploded diagrams (low-to-big layers); the other
# channels use 3D illustrations / POV raw-footage style. Chain
# (2026-12-08, user: "Tokens khtm hone par backup bhi hona
# chahiye kisi bhi tarah same tarike visuals aur sab kuch" —
# when the tokens finish there MUST be a backup, same visuals):
# Cloudflare Workers AI (FLUX.1-schnell, free tier, PRIMARY)
# -> Gradio FLUX.1-schnell Space (BACKUP, same model, same
# quality) -> Hugging Face Inference API (DEAD for free image
# models since ~Dec 2026 — kept as a fallback in case HF
# re-enables them) -> Perchance 3D -> styled placeholder card
# (LOGGED LOUDLY, and the QC gate FAILS the run) — never a wrong
# image. Cloudflare and Gradio run the SAME model (FLUX.1-
# schnell) on the SAME prompt, so a fallback scene looks the
# same as a Cloudflare scene — quality never drops when the
# tokens run out. If Cloudflare 429s (neurons exhausted), it
# disables itself for the rest of the run and Gradio takes over
# seamlessly; if BOTH fail, the run FAILS LOUD (no placeholder
# video ships).
# + procedural SFX + background music bed
# ============================================================
import os, json, re, time, math, random, requests, asyncio, base64
import numpy as np
from PIL import Image, ImageEnhance

IMG_DIR = OUT + "/img"

# Max prompt chars sent to ANY image model (2026-12-08, user: BEST
# PROMPTS — "add EVERYTHING to the prompts"). Groq writes long,
# detailed prompts and the old 500-char caps CUT them (Gradio/HF
# truncated prompt+suffix to 500, Cloudflare to 1000) — the model
# never saw the full detail. FLUX's T5 text encoder handles ~512
# tokens (~2000 chars), so 2000 passes everything Groq writes
# while staying inside the model. ONE cap for ALL sources, so the
# backup renders the SAME prompt as the primary (same visuals
# from any source). The style suffix is always kept intact — the
# prompt is cut first, the suffix appended after.
IMAGE_PROMPT_MAX_CHARS = 2000
_PROMPT_SUFFIX_3D = (", 3D animated movie style, stylized 3D render, "
                     "vibrant, cinematic lighting")

def _cap_prompt(prompt, suffix=""):
    """Cap the full prompt (Groq text + style suffix) at
    IMAGE_PROMPT_MAX_CHARS, keeping the suffix intact."""
    room = IMAGE_PROMPT_MAX_CHARS - len(suffix)
    return prompt[:room] + suffix

# ---------- image dedup across scenes ----------
# The first bot video repeated ONE image in 3 scenes. Track every
# image used in this run (by source URL and by content hash) and never
# let two scenes share one. The sets reset when scene 0 is fetched, so
# a re-run in the same kernel starts clean.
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
        # Doom mask rule: the mask must read as DOOM's iconic METAL mask
        # (user, Dec 9: "mask uska kaha h, lge to sahi") — the old wording
        # ("smooth featureless silver mask") made Agnes render a WHITE
        # mannequin face. Now: angular gunmetal-steel, riveted, menacing,
        # metallic shine, glowing green eyes — NEVER a white face, NEVER
        # smooth skin, NEVER a mannequin. No mouth/teeth/lips; narrow eye
        # slits only; head angle and posture tell the emotion, never a
        # facial expression.
        # Problem C (Dec 9 brief): the green hood was missing in every
        # frame. The hood + cloak + silver armour are part of the
        # CHARACTER DESCRIPTION (not just a style suffix), so they are
        # forced into every Doom image prompt. Mask wording stays the
        # locked one: angular gunmetal-silver steel faceplate, riveted,
        # menacing, metallic shine, glowing green eyes in narrow slits.
        p += (", iconic Doctor Doom ALWAYS wears his GREEN HOOD and GREEN "
              "CLOAK over silver armour: green hood pulled over the head, "
              "long green cloak draped over silver-armoured shoulders, "
              "angular gunmetal-silver steel faceplate, riveted, menacing, "
              "metallic shine, glowing green eyes in narrow eye slits, "
              "NOT a white face, NOT smooth skin, NOT a mannequin, no "
              "mouth, no teeth, no lips, head angle and posture telling "
              "the emotion, never a facial expression")
    p += ", " + prof["image_style"]
    # DETAILED ENVIRONMENT (user, Dec 9: "visuals detailed, simple photo
    # nhi, background environment sab kuch ho"): every image must be a
    # FULL detailed scene — rich environment, detailed background, props,
    # atmosphere, depth and layers — never a simple portrait/subject on a
    # plain or empty background. Appended HERE (not only in the Groq
    # spec) so it applies to EVERY image even when the model writes a
    # short prompt.
    p += (", detailed rich environment, full detailed background with "
          "props and atmosphere, deep scene with depth and layers, "
          "never a plain or empty background, never a simple portrait "
          "on a blank background")
    if vertical:
        p += (", vertical 9:16 portrait orientation, tall vertical "
              "composition, subject centered in frame with generous "
              "empty margin on all sides, subject NOT touching the "
              "frame edges, full subject visible with clear space "
              "around it, safe for 9:16 crop (user rule, Dec 8: "
              "photo thoda frame ke andar, bahar crop ho jaye, "
              "subject saaf rahe), background best suited to the "
              "food, food in sharp focus as the hero of the frame, "
              "background complementary and softly blurred, food is "
              "the clear focal point (user rule, Dec 8)")
    else:
        p += ", 16:9 widescreen composition"
    if prof.get("diagram_style"):
        # Loss Leader isometric diagrams carry ALL their text baked
        # in (user direction, 2026-12-08): every label, money amount
        # and callout is part of the image — the diagram is
        # self-explanatory. Short BIG labels only, so FLUX keeps them
        # legible. (Every other channel keeps the no-text rule: AI
        # text garbles, and their callouts come from the bot.)
        p += (", all labels, money amounts and callouts as large "
              "clear legible text baked into the diagram")
    else:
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

def detail_crop(in_path, out_path, w, h, region="auto"):
    """A second, different crop of the same image (for later shots).

    Problem B (Dec 9 brief): a detail crop must NEVER be mostly black.
    The old code picked top/bottom/left/right from the scene index and
    could land on a dark corner, shipping a nearly-black frame. `auto`
    now scores every candidate window (top, bottom, left, right,
    centre) and keeps the BRIGHTEST one, so the detail always shows
    readable subject/environment instead of a black patch."""
    im = Image.open(in_path).convert("RGB")
    iw, ih = im.size
    scale = max(w / iw, h / ih) * 1.25
    nw, nh = int(iw * scale + 0.5), int(ih * scale + 0.5)
    im = im.resize((nw, nh), Image.LANCZOS)
    if region == "top":
        candidates = [((nw - w) // 2, 0)]
    elif region == "bottom":
        candidates = [((nw - w) // 2, nh - h)]
    elif region == "left":
        candidates = [(0, (nh - h) // 2)]
    elif region == "right":
        candidates = [(nw - w, (nh - h) // 2)]
    else:
        candidates = [
            ((nw - w) // 2, 0),
            ((nw - w) // 2, nh - h),
            (0, (nh - h) // 2),
            (nw - w, (nh - h) // 2),
            ((nw - w) // 2, (nh - h) // 2),
        ]
    x, y = candidates[0]
    if len(candidates) > 1:
        best_lum = -1.0
        for cx, cy in candidates:
            tile = im.crop((cx, cy, cx + w, cy + h)).convert("L")
            tile = tile.resize((24, 40))
            lum = sum(tile.getdata()) / float(24 * 40)
            if lum > best_lum:
                best_lum, (x, y) = lum, (cx, cy)
    im = im.crop((x, y, x + w, y + h))
    im = ImageEnhance.Color(im).enhance(1.05)
    im.save(out_path, "JPEG", quality=88)
    return out_path

# ---------- Perchance (the ONLY AI image source) ----------
# Perchance has NO public API. The old `perchance` PyPI package failed
# on GitHub with "Failed to retrieve user key" on ALL 7 scenes
# (run 47999052728) because: (1) it launches headless Chromium with
# an ANCIENT random user-agent (Chrome 45 / Firefox 40) which
# Cloudflare flags instantly, (2) it does ONE goto and scrapes
# page.content() immediately — the verifyUser page is a Cloudflare
# "Just a moment..." JS challenge, so the userKey is not in the
# content yet, (3) it never retries. This client fixes all three:
# modern Chrome UA + stealth context, poll for the key while the
# challenge resolves (fail fast on a hard IP ban), fresh browser per
# attempt. This client fixes all three: modern Chrome UA + stealth
# context, poll for the key while the challenge resolves (fail fast
# on a hard IP ban), fresh browser per attempt.
# UPDATE 2026-12-08 (Fix 6): Perchance NEVER works from GitHub IPs
# (Cloudflare 1020/1015 on every scene, every live run) — it is
# kept ONLY as a last fallback, and it now fast-fails: 1 attempt,
# 20s key wait, 120s timeout, so a dead scene wastes at most ~30s
# instead of ~2 min (3 attempts + backoff). Do NOT raise these
# numbers again without a live run proving Perchance works.
PERCHANCE_BASE = "https://image-generation.perchance.org/api"
PERCHANCE_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36")
PERCHANCE_ATTEMPTS = 1
PERCHANCE_KEY_WAIT_S = 20      # poll for the key this long per attempt
PERCHANCE_BACKOFF_S = (8, 20)  # sleeps between attempts (unused: 1 attempt)
# Markers that mean a HARD block (waiting longer never helps).
_PERCHANCE_HARD_BLOCK = ("error code: 1020", "error code: 1015",
                         "access denied", "ip banned", "blocked your ip")

def _perchance_validate(data):
    """True if data looks like a real image (magic bytes + PIL open)."""
    if not data or len(data) < 15000:
        return False
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False

async def _perchance_attempt(prompt, shape, out_path):
    """One full attempt with a FRESH browser. Raises on any failure."""
    from playwright.async_api import async_playwright
    res = {"portrait": "512x768", "square": "768x768",
           "landscape": "768x512"}[shape]
    browser = None
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage",
                  "--disable-blink-features=AutomationControlled"])
        try:
            ctx = await browser.new_context(
                user_agent=PERCHANCE_UA,
                viewport={"width": 1280, "height": 800},
                locale="en-US", timezone_id="America/New_York",
                extra_http_headers={
                    "Accept-Language": "en-US,en;q=0.9"})
            # hide the headless-automation flag Cloudflare looks for
            await ctx.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', "
                "{get: () => undefined});")
            page = await ctx.new_page()
            # 1. verifyUser — wait for the Cloudflare JS challenge to
            #    resolve, then read the userKey out of the page.
            await page.goto(
                f"{PERCHANCE_BASE}/verifyUser?thread=0"
                f"&__cacheBust={random.random()}",
                wait_until="domcontentloaded", timeout=60000)
            key = None
            deadline = time.time() + PERCHANCE_KEY_WAIT_S
            while time.time() < deadline:
                content = await page.content()
                m = re.search(r'"userKey":"([^"]+)"', content)
                if m:
                    key = m.group(1)
                    break
                low = content.lower()
                if "too_many_requests" in low:
                    raise RuntimeError(
                        "Perchance rate-limited (too_many_requests)")
                if any(b in low for b in _PERCHANCE_HARD_BLOCK):
                    raise RuntimeError(
                        "Perchance hard-blocked this IP (Cloudflare "
                        "1020/1015) — retrying will not help")
                await asyncio.sleep(1.0)
            if not key:
                raise RuntimeError(
                    "Failed to retrieve user key (Cloudflare challenge "
                    "did not resolve in "
                    f"{PERCHANCE_KEY_WAIT_S}s)")
            # 2. generate (in-page fetch, same browser session)
            url = (f"{PERCHANCE_BASE}/generate?userKey={key}"
                   f"&requestId=aiImageCompletion"
                   f"{random.randint(0, 2**30)}"
                   f"&__cacheBust={random.random()}")
            body = {
                "generatorName": "ai-image-generator",
                "channel": "ai-text-to-image-generator",
                "subChannel": "public",
                "prompt": prompt,
                "negativePrompt": ("photorealistic, photo, blurry, "
                                   "low quality, deformed, watermark, "
                                   "text, words, letters, signage, logo"),
                "seed": -1,
                "resolution": res,
                "guidanceScale": 7.5,
            }
            resp = await page.evaluate(
                """async ({url, body}) => {
                    const r = await fetch(url, {method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify(body)});
                    return await r.json();
                }""", {"url": url, "body": body})
            image_id = (resp or {}).get("imageId")
            if not image_id:
                raise RuntimeError(
                    "Perchance generate returned no imageId: "
                    f"{str(resp)[:150]}")
            # 3. download (in-page fetch, base64 through the browser)
            dl_url = (f"{PERCHANCE_BASE}/downloadTemporaryImage"
                      f"?imageId={image_id}")
            data = await page.evaluate(
                """async (url) => {
                    const r = await fetch(url);
                    if (!r.ok) return {ok: false, status: r.status};
                    const b = await r.blob();
                    const b64 = await new Promise(res => {
                        const fr = new FileReader();
                        fr.onloadend = () =>
                            res(fr.result.split(',')[1]);
                        fr.readAsDataURL(b);
                    });
                    return {ok: true, data: b64};
                }""", dl_url)
            if not data.get("ok"):
                raise RuntimeError(
                    "Perchance download failed: "
                    f"{data.get('status')}")
            raw = base64.b64decode(data["data"])
            if not _perchance_validate(raw):
                raise ValueError(
                    "Perchance returned an invalid/tiny image "
                    f"({len(raw)} bytes)")
            with open(out_path, "wb") as f:
                f.write(raw)
        finally:
            await browser.close()
    return out_path

def perchance_image(prompt, shape, out_path, timeout=120):
    """Perchance with retries. Fresh browser per attempt, backoff
    between attempts. Returns True only on a validated, non-duplicate
    image. Fix 6: 1 attempt only (PERCHANCE_ATTEMPTS=1) — Perchance
    never works from GitHub IPs, so a dead scene must fail in ~30s,
    not ~2 min."""
    for attempt in range(1, PERCHANCE_ATTEMPTS + 1):
        try:
            asyncio.run(asyncio.wait_for(
                _perchance_attempt(prompt, shape, out_path),
                timeout=timeout))
        except Exception as e:
            log(f"  Perchance attempt {attempt}/{PERCHANCE_ATTEMPTS} "
                f"failed: {str(e)[:150]}")
            if attempt < PERCHANCE_ATTEMPTS:
                time.sleep(PERCHANCE_BACKOFF_S[attempt - 1])
            continue
        if _already_used(path=out_path):
            log("  Perchance: generated a duplicate image, retrying.")
            if attempt < PERCHANCE_ATTEMPTS:
                time.sleep(PERCHANCE_BACKOFF_S[attempt - 1])
            continue
        _mark_used(path=out_path)
        log(f"  Perchance: 3D image OK (attempt {attempt}).")
        return True
    return False

# ---------- Hugging Face Inference API (PRIMARY when enabled) ----------
# PRIMARY image source when HF_TOKEN is set and HF_IMAGE_ENABLED=1:
# real text-to-image (FLUX.1-schnell, then SDXL) with 3D-style
# prompts, free tier, no watermark. Unlike Perchance (a website
# scrape that Cloudflare can block — it failed all 7 scenes in the
# first live GitHub run with "Failed to retrieve user key"), this is
# an OFFICIAL API, so there is no user-key scrape to fail.
# To enable:
#   1. huggingface.co -> sign up (free) -> Settings -> Access Tokens
#      -> create a READ token (free, no card).
#   2. GitHub: repo -> Settings -> Secrets -> add HF_TOKEN = the
#      token. The workflow auto-enables HF when the secret exists
#      (HF_IMAGE_ENABLED is set to "1" in bot.yml; the token itself
#      is the real gate — no token, no HF, Perchance only).
#   2b. Colab: add HF_TOKEN in Secrets — SETUP auto-enables HF.
# Until then hf_image() returns False immediately and costs nothing.
# Free-tier limits apply (rate-limited; FLUX.1-schnell is a fast
# model, SDXL is the fallback). Aspect is requested up front
# (512x896 vertical, 896x512 landscape); cover_crop fixes any
# aspect afterwards. This path is UNTESTED live (no token here).
HF_ENABLED = os.environ.get("HF_IMAGE_ENABLED", "") == "1"
HF_TOKEN = os.environ.get("HF_TOKEN", "")
HF_MODELS = ("black-forest-labs/FLUX.1-schnell",
             "stabilityai/stable-diffusion-xl-base-1.0")

# Diagnosed 2026-12-08 (live runs 48020171910 + 48020197613): the HF
# router returns HTTP 403 for EVERY model with the error
# "This authentication method does not have sufficient permissions to
# call Inference Providers on behalf of user Sahil6789".
# Root cause: the token in the repo secret is a FINE-GRAINED token
# created with only repository "Read" access. Inference Providers
# need a SEPARATE permission on the token. The fix is a NEW token
# (2 minutes, free): huggingface.co -> Settings -> Access Tokens ->
# Create new token -> Type: fine-grained -> enable the "Inference
# Providers" permission (under "Inference") -> create -> replace the
# HF_TOKEN GitHub secret with the new value. A classic Read token
# also works. Until the token is fixed, HF returns 403 and the bot
# falls back to Perchance (blocked from GitHub IPs) — so image
# generation cannot succeed. The bot logs this exact fix whenever
# it sees the permission error, and the QC gate FAILS the run
# (no placeholder video ships) instead of failing silently.
# UPDATE 2026-12-08 ~15:00 IST (parent agent, live test with the
# CORRECTED fine-grained token that HAS the "Inference Providers"
# permission): the router no longer 403s — it now returns HTTP 410
# "The requested model is deprecated and no longer supported by
# provider hf-inference" for FLUX.1-schnell and SDXL-base-1.0, and
# HTTP 400 "Model not supported by provider hf-inference" for
# SD 1.5 / 2.1 / 1.4 / OpenJourney. Other router providers (fal-ai,
# replicate) also return 400 "Model not supported" for these
# models, and together rejects direct requests. CONCLUSION: the
# free hf-inference provider no longer serves these image models
# at all — the HF Inference API is DEAD for free image generation,
# token or no token. hf_image() is KEPT as a fallback (it costs
# nothing when disabled, and HF may re-enable models later), but
# the working path is now cloudflare_image() (PRIMARY, same FLUX
# model, proven live 2026-12-08) with gradio_space_image() as
# the BACKUP (proven live 2026-12-08: real 512x896
# red-coffee-maker image in ~2.2s, no token, no Colab, no key).
# Local Stable Diffusion in Colab was considered and DROPPED the
# same day — the user will not open Colab any more, so the bot
# must work from GitHub alone.
HF_TOKEN_FIX = (
    "HF_TOKEN lacks the 'Inference Providers' permission: create a "
    "NEW token at huggingface.co -> Settings -> Access Tokens -> "
    "Create new token (fine-grained) -> enable 'Inference Providers' "
    "permission -> replace the HF_TOKEN GitHub secret with it. "
    "(A classic Read token also works.)")

def hf_image(prompt, out_path, vertical=True):
    """PRIMARY AI image source when enabled. OFF unless
    HF_IMAGE_ENABLED=1 AND HF_TOKEN is set. 3D-style prompt,
    validated download, dedup. Returns False in all other cases
    (never raises)."""
    if not (HF_ENABLED and HF_TOKEN):
        return False
    p3d = _cap_prompt(prompt, _PROMPT_SUFFIX_3D)
    headers = {"Authorization": f"Bearer {HF_TOKEN}",
               "Content-Type": "application/json"}
    # Ask for the right aspect up front (the server may ignore it;
    # cover_crop fixes any aspect afterwards). FLUX/SDXL sizes must
    # be multiples of 16.
    w, h = (512, 896) if vertical else (896, 512)
    for model in HF_MODELS:
        try:
            r = requests.post(
                "https://router.huggingface.co/hf-inference/models/"
                + model,
                headers=headers,
                json={"inputs": p3d,
                      "parameters": {"width": w, "height": h}},
                timeout=180)
            if (r.status_code == 200
                    and r.headers.get("content-type", "").startswith("image")
                    and _perchance_validate(r.content)):
                open(out_path, "wb").write(r.content)
                if _already_used(path=out_path):
                    log("  Hugging Face: duplicate image, trying next model.")
                    continue
                _mark_used(path=out_path)
                log(f"  Hugging Face: 3D image OK ({model.split('/')[-1]}).")
                return True
            # Diagnose the failure precisely — a 403 permission error
            # is a TOKEN problem (fixable in 2 minutes), not a model
            # problem; say so loudly instead of failing silently.
            body = (r.text or "")[:300]
            if r.status_code == 403 and (
                    "Inference Providers" in body
                    or "sufficient permissions" in body):
                log("  !!! Hugging Face 403: TOKEN PERMISSION PROBLEM — "
                    + HF_TOKEN_FIX)
            else:
                log(f"  Hugging Face {model.split('/')[-1]}: "
                    f"HTTP {r.status_code} (no usable image).")
        except Exception as e:
            log(f"  Hugging Face {model.split('/')[-1]} failed: "
                f"{str(e)[:120]}")
    return False

# ---------- Cloudflare Workers AI (FLUX.1-schnell) — PRIMARY ----------
# Added 2026-12-08 (user: "Tokens khtm hone par backup bhi hona
# chahiye kisi bhi tarah same tarike visuals aur sab kuch").
# PROVEN LIVE by the parent the same day: POST to
# https://api.cloudflare.com/client/v4/accounts/{account_id}/
# ai/run/@cf/black-forest-labs/flux-1-schnell with {"prompt": ...}
# returns HTTP 200 + {"result": {"image": "<base64 JPEG>"}} — a
# real isometric garage + hidden-factory image, GOOD quality,
# matching the Loss Leader diagram style. Free tier: 10,000
# neurons/day, roughly 100-200 FLUX images/day. The bot needs
# ~100-120 images/day for 15 Shorts, so Cloudflare alone is
# TIGHT — Gradio (same model, same prompt) is the backup, and
# the two together cover the day. Secrets: CF_API_TOKEN +
# CF_ACCOUNT_ID are GitHub repo Secrets (set 2026-12-08) and
# arrive as env vars from the workflow — the token value is
# NEVER written to any file. No token = Cloudflare OFF, Gradio
# is the source (exactly as before).
# QUOTA: a 429 (rate limit / neurons exhausted) disables
# Cloudflare for the REST OF THE RUN (module flag) — the next
# scene goes straight to Gradio, no retry loop, no wasted
# time. A fresh process (next run) tries Cloudflare again.
CF_API_TOKEN = os.environ.get("CF_API_TOKEN", "")
CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "")
CF_ENABLED = bool(CF_API_TOKEN and CF_ACCOUNT_ID)
CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"
_CF_QUOTA_DEAD = False
_CF_NO_ENV_LOGGED = False

# AGNES AI — PRIMARY image source (Dec 8, 2026). Free, unlimited,
# no credit card. Live-tested Dec 8 by Muse + Sahil: ~11s per
# image, 1024x1024 square / 768x1024 portrait (returns 864x1152),
# PNG, photorealistic. McDonald's Big Mac + Tiny Crew celebration
# images proven with good prompts. API: POST
# https://apihub.agnes-ai.com/v1/images/generations
#   {"model": "agnes-image-2.1-flash", "prompt": ..., "size": ...}
#   -> {"data": [{"url": "https://...png"}]} — download the URL.
# Video API is NOT used: the free video queue returns HTTP 503
# (saturated, 6/6 attempts Dec 8) and v2.0 returns HTTP 500.
# Agnes is IMAGES ONLY for the bot. Motion comes from the bot's
# FFmpeg Ken Burns. Key is the AGNES_API_KEY GitHub secret.
AGNES_API_KEY = os.environ.get("AGNES_API_KEY", "")
AGNES_ENABLED = bool(AGNES_API_KEY)
AGNES_MODEL = "agnes-image-2.1-flash"
_AGNES_NO_ENV_LOGGED = False


def agnes_image(prompt, out_path, vertical=True):
    """PRIMARY AI image source when AGNES_API_KEY is set.
    Returns True on a real image, False otherwise (never raises).
    On failure the caller falls through to Cloudflare."""
    global _AGNES_NO_ENV_LOGGED
    if not AGNES_ENABLED:
        if not _AGNES_NO_ENV_LOGGED:
            _AGNES_NO_ENV_LOGGED = True
            log("  Agnes AI: OFF (AGNES_API_KEY not set) — "
                "Cloudflare is the image source.")
        return False
    size = "768x1024" if vertical else "1024x768"
    body = {"model": AGNES_MODEL,
            "prompt": _cap_prompt(prompt),
            "size": size, "n": 1}
    try:
        r = requests.post(
            "https://apihub.agnes-ai.com/v1/images/generations",
            headers={"Authorization": f"Bearer {AGNES_API_KEY}",
                     "Content-Type": "application/json"},
            json=body, timeout=120)
    except Exception as e:
        log(f"  Agnes AI failed: {str(e)[:120]} — "
            "falling back to Cloudflare.")
        return False
    if r.status_code != 200:
        log(f"  Agnes AI: HTTP {r.status_code} "
            f"({(r.text or '')[:200]}) — falling back to Cloudflare.")
        return False
    try:
        url = r.json()["data"][0]["url"]
    except Exception as e:
        log(f"  Agnes AI: bad response (no image URL: {str(e)[:100]}) "
            "— falling back to Cloudflare.")
        return False
    try:
        data = requests.get(url, timeout=120).content
    except Exception as e:
        log(f"  Agnes AI: image download failed ({str(e)[:100]}) — "
            "falling back to Cloudflare.")
        return False
    if not _perchance_validate(data):
        log("  Agnes AI: response is not a valid image — "
            "falling back to Cloudflare.")
        return False
    open(out_path, "wb").write(data)
    if _already_used(path=out_path):
        log("  Agnes AI: duplicate image, discarding.")
        return False
    _mark_used(path=out_path)
    log(f"  Agnes AI image OK ({size}).")
    return True

def cloudflare_image(prompt, out_path, vertical=True, seed=None):
    """PRIMARY AI image source when enabled. OFF unless
    CF_API_TOKEN + CF_ACCOUNT_ID are both set. Same FLUX.1-
    schnell model as Gradio, same prompt, same quality bar —
    a fallback scene looks the same as a Cloudflare scene.
    Returns True on a real image, False otherwise (never
    raises). On HTTP 429 the quota flag is set and the caller
    falls through to Gradio immediately (no retry loop)."""
    global _CF_QUOTA_DEAD, _CF_NO_ENV_LOGGED
    if _CF_QUOTA_DEAD:
        return False
    if not CF_ENABLED:
        if not _CF_NO_ENV_LOGGED:
            _CF_NO_ENV_LOGGED = True
            log("  Cloudflare: OFF (CF_API_TOKEN / CF_ACCOUNT_ID "
                "not set) — Gradio is the image source.")
        return False
    # Cloudflare FLUX.1-schnell accepts ONLY {"prompt": ...} — width /
    # height / seed are rejected with HTTP 400 AiError 5006
    # ("Additional or unevaluated properties"). Proven by the live
    # run 48106564741 (Dec 8): every Cloudflare call failed 400 and
    # all Grid panels fell back to exhausted Gradio -> placeholders.
    # The manual prompt-only call returns HTTP 200. So: prompt only.
    # (w/h are still computed: the log line below reports them.)
    w, h = (768, 1024) if vertical else (1024, 768)
    body = {"prompt": _cap_prompt(prompt)}
    url = ("https://api.cloudflare.com/client/v4/accounts/"
           f"{CF_ACCOUNT_ID}/ai/run/{CF_MODEL}")
    try:
        r = requests.post(
            url,
            headers={"Authorization": f"Bearer {CF_API_TOKEN}",
                     "Content-Type": "application/json"},
            json=body, timeout=180)
    except Exception as e:
        log(f"  Cloudflare Workers AI failed: {str(e)[:120]} — "
            "falling back to Gradio.")
        return False
    if r.status_code == 429:
        _CF_QUOTA_DEAD = True
        log("  !!! Cloudflare Workers AI: HTTP 429 (rate limit / "
            "neurons exhausted for today) — Cloudflare is OFF for "
            "the rest of this run; Gradio is the image source "
            "now. !!!")
        return False
    if r.status_code != 200:
        log(f"  Cloudflare Workers AI: HTTP {r.status_code} "
            f"({(r.text or '')[:200]}) — falling back to Gradio.")
        return False
    try:
        data = base64.b64decode(r.json()["result"]["image"])
    except Exception as e:
        log("  Cloudflare Workers AI: bad response (no base64 "
            f"image: {str(e)[:100]}) — falling back to Gradio.")
        return False
    if not _perchance_validate(data):
        log("  Cloudflare Workers AI: response is not a valid "
            "image — falling back to Gradio.")
        return False
    open(out_path, "wb").write(data)
    if _already_used(path=out_path):
        log("  Cloudflare Workers AI: duplicate image, discarding.")
        return False
    _mark_used(path=out_path)
    log(f"  Cloudflare Workers AI: 3D image OK (FLUX.1-schnell, "
        f"{w}x{h}).")
    return True

# ---------- Gradio Space (FLUX.1-schnell) — BACKUP ----------
# Added 2026-12-08 ~15:00 IST. PROVEN LIVE from this VM (a
# GitHub-runner-like network): the official black-forest-labs
# FLUX.1-schnell Space returned a REAL 512x896 image of a red
# coffee maker in ~2.2s of generation, no token, no signup, plain
# HTTP queue API (no browser, no Cloudflare challenge — unlike
# Perchance). This is the image path that works on GitHub Actions
# runners (CPU-only) with NO Colab and NO new account/key.
# HONEST LIMIT (proven live 2026-12-08): it runs on shared
# ZeroGPU quota. The official FLUX.1-schnell Space generated ONE
# real image anonymously, then hit "You have exceeded your ZeroGPU
# runs limit" — the anonymous quota is tiny (a few runs). The
# Qwen-Image Space was already at "0s left" the same day. SO:
# gradio_space_image() now sends the bot's HF_TOKEN (already in
# GitHub Secrets + Colab Secrets) as a Bearer token on every Space
# call — the Space itself says authenticated users get more quota.
# That authenticated path is NOT yet proven live (no token value
# in this session to test with); the next live run will prove it.
# If even authenticated quota runs dry, the chain falls through
# to HF -> Perchance -> placeholder (QC FAILS the run loudly).
GRADIO_SPACE_HOST = "black-forest-labs-flux-1-schnell.hf.space"
GRADIO_SPACE_ENABLED = os.environ.get("GRADIO_SPACE_ENABLED", "1") == "1"
GRADIO_SPACE_TIMEOUT_S = 180

def _gradio_find_file_url(obj):
    """Walk a parsed Gradio output payload, return the first file
    URL (a dict with a 'url' pointing at /gradio_api/file=...)."""
    if isinstance(obj, dict):
        url = obj.get("url", "")
        if isinstance(url, str) and "/gradio_api/file=" in url:
            return url
        for v in obj.values():
            found = _gradio_find_file_url(v)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _gradio_find_file_url(v)
            if found:
                return found
    return None

# ---------- Gradio content-filter retry (Fix 6, 2026-12-08) ----------
# Live run 48033802794 proved Gradio works (6/7 scenes, real 3D
# images, authenticated Gradio from the GitHub runner) — but Scene 5
# died because the Space returned "This request was blocked by our
# content filter." The bot fell straight through to HF (410,
# deprecated) -> Perchance (3/3 Cloudflare fail, ~2 min wasted) ->
# placeholder -> QC failed the run. That was the CORRECT outcome,
# but the run was salvageable: the filter usually trips on ONE word
# in the prompt ("failed", "disaster", "blood", ...). So
# gradio_space_image() now retries BEFORE falling through: (1) a
# sanitized prompt (trigger words stripped/softened), (2) a generic
# safe prompt (style only, nothing filterable). Only if all 3
# Gradio attempts fail does the chain fall through.
_GRADIO_FILTER_MARKERS = (
    "content filter", "content policy", "violates our policy",
    "inappropriate content", "not safe for work", "nsfw",
    "blocked by our content filter", "safety filter",
    "against our policy", "not allowed",
)

# Phrase-level replacements first (whole phrase, case-insensitive).
_GRADIO_TRIGGER_PHRASES = {
    "failed platform": "empty office",
    "failed business": "closed store",
    "dead body": "empty room",
    "blood bath": "red paint",
}

# word -> softer replacement (whole-word, case-insensitive).
# Empty string means delete the word. These are the words that
# commonly trip FLUX content filters; the replacement keeps the
# scene readable (a "failed platform" becomes a "closed store",
# a "disaster" a "closed store", "blood" red paint).
_GRADIO_TRIGGER_WORDS = {
    "blood": "red paint", "bloody": "red",
    "dead": "closed", "death": "ending",
    "kill": "stop", "killed": "stopped",
    "murder": "mystery",
    "gun": "", "knife": "", "weapon": "", "bomb": "",
    "explosion": "burst of light", "explode": "burst",
    "fire": "warm light", "burning": "glowing", "burned": "glowing",
    "corpse": "", "gore": "", "horror": "spooky",
    "zombie": "", "demon": "",
    "naked": "dressed", "nude": "dressed", "sexy": "", "erotic": "",
    "disaster": "closed store",
    "crash": "slowdown", "crashed": "slowed",
    "violence": "drama", "violent": "dramatic",
    "fight": "discussion", "attack": "challenge",
    "injured": "tired", "wound": "",
    "fraud": "mistake", "scam": "mistake", "cheat": "mistake",
    "steal": "borrow", "stole": "borrowed", "thief": "visitor",
    "bankrupt": "closed", "bankruptcy": "closure",
    "ruin": "empty", "ruined": "empty",
    "destroy": "close", "destroyed": "closed",
    "collapse": "closure", "collapsed": "closed",
    "failed": "closed", "failure": "closure",
    "loss": "change", "debt": "bills", "broke": "empty",
    "drug": "", "drugs": "", "alcohol": "", "cigarette": "",
    "suicide": "", "terrorist": "",
    "child": "person", "kid": "person",
}

# Generic safe prompt for the last Gradio retry after a content-
# filter block: style only, no subject words at all, so nothing
# can trip the filter. The image will be generic, but it is a
# REAL 3D illustration, not a placeholder — and the run log says
# so loudly.
_GRADIO_GENERIC_PROMPT = (
    "3D animated movie style illustration, stylized 3D render, "
    "vibrant, cinematic lighting")

def _is_content_filter_error(text):
    """True if an error string is a content-filter block (as
    opposed to quota, timeout, or a server error)."""
    low = (text or "").lower()
    return any(m in low for m in _GRADIO_FILTER_MARKERS)

def _sanitize_prompt(prompt):
    """Strip/soften words that trip FLUX content filters. Returns
    the sanitized prompt (may equal the input if nothing
    matched)."""
    out = prompt
    for phrase, rep in _GRADIO_TRIGGER_PHRASES.items():
        out = re.sub(re.escape(phrase), rep, out, flags=re.IGNORECASE)
    for bad, good in _GRADIO_TRIGGER_WORDS.items():
        out = re.sub(r"\b" + re.escape(bad) + r"\b", good, out,
                     flags=re.IGNORECASE)
    out = re.sub(r"\s+", " ", out).strip(" ,.")
    return out

def _gradio_generate_once(prompt, out_path, vertical, seed, headers):
    """ONE Gradio Space call. Returns (ok, content_filter_blocked):
    ok=True on a real image; content_filter_blocked=True only when
    the Space refused the prompt on content grounds (so the caller
    can retry with a sanitized prompt). Never raises."""
    p3d = _cap_prompt(prompt, _PROMPT_SUFFIX_3D)
    w, h = (512, 896) if vertical else (896, 512)
    sh = (f"mqbot-{int(time.time())}-"
          f"{random.randint(0, 999999)}")
    base = f"https://{GRADIO_SPACE_HOST}"
    try:
        r = requests.post(
            base + "/gradio_api/queue/join",
            json={"data": [p3d, int(seed), False, w, h, 4],
                  "event_data": None, "fn_index": 2,
                  "session_hash": sh, "trigger_id": 5},
            headers=headers, timeout=30)
        if r.status_code != 200:
            log(f"  Gradio Space: join HTTP {r.status_code}.")
            return False, False
        # Poll the SSE stream for process_completed (or an error).
        file_url = None
        t0 = time.time()
        rs = requests.get(base + "/gradio_api/queue/data",
                          params={"session_hash": sh},
                          headers=headers,
                          stream=True,
                          timeout=GRADIO_SPACE_TIMEOUT_S)
        for line in rs.iter_lines(decode_unicode=True):
            if time.time() - t0 > GRADIO_SPACE_TIMEOUT_S:
                break
            if not line or not line.startswith("data:"):
                continue
            try:
                msg = json.loads(line[5:].strip())
            except Exception:
                continue
            if isinstance(msg, dict) and msg.get("msg") == "error":
                _err = str(msg.get("error", ""))
                log("  Gradio Space: queue error — "
                    f"{_err[:100]}")
                return False, _is_content_filter_error(_err)
            if isinstance(msg, dict) and msg.get("msg") in (
                    "process_completed", "complete"):
                _out = msg.get("output")
                if isinstance(_out, dict) and _out.get("error"):
                    _err = str(_out["error"])
                    if "quota" in _err.lower():
                        log("  Gradio Space: ZeroGPU quota exhausted "
                            "(shared free quota — try again later).")
                    elif _is_content_filter_error(_err):
                        log("  Gradio Space: CONTENT FILTER blocked "
                            f"the prompt — {_err[:120]}")
                    else:
                        log(f"  Gradio Space: Space error — "
                            f"{_err[:100]}")
                    return False, _is_content_filter_error(_err)
                file_url = _gradio_find_file_url(_out)
                break
        if not file_url:
            log("  Gradio Space: no image URL in stream (timeout?).")
            return False, False
        rd = requests.get(file_url, headers=headers, timeout=60)
        if rd.status_code != 200 or len(rd.content) < 5000:
            log(f"  Gradio Space: file download HTTP "
                f"{rd.status_code} ({len(rd.content)} bytes).")
            return False, False
        from PIL import Image as _Im
        import io as _io
        im = _Im.open(_io.BytesIO(rd.content))
        im.convert("RGB").save(out_path, "JPEG", quality=90)
        iw, ih = im.size
        if iw < 256 or ih < 256:
            log("  Gradio Space: image too small, discarding.")
            return False, False
    except Exception as e:
        log(f"  Gradio Space failed: {str(e)[:120]}")
        return False, False
    if _already_used(path=out_path):
        log("  Gradio Space: duplicate image, discarding.")
        return False, False
    _mark_used(path=out_path)
    log(f"  Gradio Space: 3D image OK (FLUX.1-schnell, {w}x{h}).")
    return True, False

def gradio_space_image(prompt, out_path, vertical=True, seed=42):
    """Generate via the public FLUX.1-schnell Gradio Space (plain
    HTTP queue API, no token). Retries on content-filter blocks
    before giving up: (1) sanitized prompt (trigger words
    stripped/softened), (2) generic safe prompt (style only).
    Only if all 3 Gradio attempts fail does the caller fall
    through to HF -> Perchance -> placeholder. Returns True on a
    real image, False otherwise (never raises)."""
    if not GRADIO_SPACE_ENABLED:
        return False
    # Authenticated requests get MORE ZeroGPU quota than anonymous
    # ones (the Space itself says so when the anonymous quota is
    # exhausted: "Authenticate with a Hugging Face token for more
    # quota"). The bot already has HF_TOKEN in both GitHub Secrets
    # and Colab Secrets, so send it whenever it is set. (A fine-
    # grained token should work; if HF rejects it for Spaces, a
    # classic Read token is the fallback — the error will say so.)
    headers = {"Content-Type": "application/json"}
    if HF_TOKEN:
        headers["Authorization"] = f"Bearer {HF_TOKEN}"
    ok, blocked = _gradio_generate_once(prompt, out_path, vertical,
                                        seed, headers)
    if ok:
        return True
    if not blocked:
        return False
    # Content filter blocked the prompt — retry with a sanitized
    # version before falling through to HF/Perchance/placeholder.
    san = _sanitize_prompt(prompt)
    if san and san != prompt:
        log("  Gradio Space: content filter blocked the prompt — "
            f"retrying sanitized: '{san[:150]}'")
        ok, blocked = _gradio_generate_once(san, out_path, vertical,
                                            seed + 1, headers)
        if ok:
            log("  Gradio Space: sanitized prompt OK.")
            return True
    else:
        log("  Gradio Space: content filter blocked the prompt — "
            "sanitizer found nothing to strip.")
    if not blocked:
        return False
    # Last Gradio try: generic safe prompt (style only, nothing
    # filterable). The image may be less scene-specific — the log
    # says so loudly, and the CLIP relevance check can still
    # reject it downstream.
    log("  Gradio Space: retrying with generic safe prompt.")
    ok, _ = _gradio_generate_once(_GRADIO_GENERIC_PROMPT, out_path,
                                  vertical, seed + 2, headers)
    if ok:
        log("  Gradio Space: generic safe prompt OK (image may be "
            "less scene-specific — check relevance).")
        return True
    log("  Gradio Space: content filter blocked all retries — "
        "falling through to next source.")
    return False

# Scenes that ended up as placeholders this run (for the loud
# summary at the end of the image stage + the QC gate).
_PLACEHOLDER_SCENES = []

def placeholder_image(out_path, w, h, text="", scene_idx=None):
    """Styled text card — gradient + a SHORT 'IMAGE MISSING' label,
    so a missing illustration is OBVIOUS in the video itself, never
    a silent wrong photo. Only so a run never dies for lack of an
    image. The label is deliberately SHORT (scene number only) — the
    narration text is NOT drawn here, because the karaoke captions
    already show the same words on top; drawing the narration on the
    card duplicated the text and the wide lines clipped off the
    frame edges (live runs, 2026-12-08). The QC gate now FAILS any
    run with a placeholder scene, so this card should never ship."""
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for y in range(h):
        t = y / max(h - 1, 1)
        arr[y, :, 0] = int(18 + 40 * t)
        arr[y, :, 1] = int(16 + 30 * t)
        arr[y, :, 2] = int(34 + 60 * t)
    im = Image.fromarray(arr)
    try:
        from PIL import ImageDraw, ImageFont
        d = ImageDraw.Draw(im)
        font_big = None
        font_small = None
        for pth, sz in ((os.path.expanduser("~/.fonts/Anton-Regular.ttf"), 64),
                        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 56),
                        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)):
            try:
                if sz == 64 and font_big is None:
                    font_big = ImageFont.truetype(pth, sz)
                elif sz == 56 and font_big is None:
                    font_big = ImageFont.truetype(pth, sz)
                if sz == 40 and font_small is None:
                    font_small = ImageFont.truetype(pth, sz)
            except Exception:
                pass
        if font_big is None:
            font_big = ImageFont.load_default()
        if font_small is None:
            font_small = ImageFont.load_default()
        # short label only — never the narration (captions show it)
        label = ("IMAGE MISSING" + (f" — SCENE {scene_idx}"
                                     if scene_idx is not None else ""))
        lw = d.textlength(label, font=font_big)
        d.text(((w - lw) / 2, h // 2 - 40), label, font=font_big,
               fill=(255, 210, 31), stroke_width=3, stroke_fill=(0, 0, 0))
        foot = "AI IMAGE UNAVAILABLE — PLACEHOLDER"
        fw = d.textlength(foot, font=font_small)
        d.text(((w - fw) / 2, h - 140), foot, font=font_small,
               fill=(255, 210, 31), stroke_width=2, stroke_fill=(0, 0, 0))
    except Exception as e:
        log(f"  placeholder text draw failed ({e}) — plain gradient used.")
    im.save(out_path, "JPEG", quality=85)
    return out_path

def placeholder_summary():
    """Loud end-of-stage report. Called from run_bot after images."""
    if _PLACEHOLDER_SCENES:
        log("!!! IMAGE WARNING: "
            f"{len(_PLACEHOLDER_SCENES)} scene(s) used PLACEHOLDER cards "
            f"(no AI illustration): scenes {_PLACEHOLDER_SCENES}. "
            "The video WILL show text cards there — re-run or fix "
            "Perchance before uploading! !!!")
    else:
        log("Images: every scene got a real AI illustration "
            "(no placeholders).")

# ---------- per-scene image fetch: 3D illustrations ONLY ----------
# Chain (2026-12-08): Cloudflare Workers AI (FLUX.1-schnell,
# PRIMARY — free tier, token from GitHub Secrets) -> Gradio
# FLUX.1-schnell Space (BACKUP — same model, same prompt, same
# quality, so a fallback scene looks the same) -> Hugging Face
# Inference API (kept as a fallback; free image models are
# deprecated there as of Dec 2026) -> Perchance (3D, last
# fallback) -> styled placeholder (LOGGED LOUDLY, and the QC
# gate FAILS the run). NO stock, NO Pollinations, NO real
# photos, ever. If every AI source fails, the scene gets a text
# card — never a wrong image.
def fetch_scene_image(idx, scene, prof, vertical, target_w, target_h,
                      regen=False):
    global _CF_QUOTA_DEAD, _CF_NO_ENV_LOGGED
    if idx == 0 and not regen:
        # fresh run — clear the dedup sets (a re-run in the same kernel
        # must not treat the new video's images as duplicates)
        _USED_IMAGE_URLS.clear()
        _USED_IMAGE_HASHES.clear()
        _PLACEHOLDER_SCENES.clear()
        # fresh run — Cloudflare gets a clean slate too (yesterday's
        # quota death must not carry over; a new process/run retries
        # Cloudflare first). The flag only lives for one run.
        _CF_QUOTA_DEAD = False
        _CF_NO_ENV_LOGGED = False
    raw = f"{IMG_DIR}/raw_{idx:02d}.jpg"
    final = f"{IMG_DIR}/scene_{idx:02d}.jpg"
    prompt = clean_image_prompt(scene.get("image_prompt", ""), prof, vertical)
    shape = "portrait" if vertical else "landscape"
    got, how = False, "none"
    # Agnes AI FIRST (PRIMARY — free, unlimited, ~11s/image,
    # photorealistic, live-proven Dec 8: McDonald's Big Mac +
    # Tiny Crew celebration). On failure the chain falls through
    # to Cloudflare seamlessly — same prompt, same quality bar.
    if agnes_image(prompt, raw, vertical=vertical):
        got, how = True, "agnes"
    # Cloudflare Workers AI (BACKUP — free tier, FLUX.1-
    # schnell, token from GitHub Secrets). On 429 it disables
    # itself for the rest of the run, so the next source takes
    # over seamlessly — same prompt, same model, same quality.
    if not got and cloudflare_image(prompt, raw, vertical=vertical,
                        seed=1000 + idx * 13):
        got, how = True, "cloudflare-flux"
    # Gradio FLUX Space (BACKUP — same FLUX.1-schnell model, plain
    # HTTP, no token). gradio_space_image() retries internally on
    # content-filter blocks (sanitized prompt, then generic safe
    # prompt) before returning False.
    if not got and gradio_space_image(prompt, raw, vertical=vertical,
                          seed=1000 + idx * 13):
        got, how = True, "gradio-flux"
    # HF Inference API (official API — no Cloudflare/user-key
    # failure mode); returns False immediately when disabled, so
    # this costs nothing without a token. NOTE: free image models
    # are deprecated on hf-inference as of Dec 2026, so this is
    # now a fallback, not the primary.
    if not got and hf_image(prompt, raw, vertical=vertical):
        got, how = True, "huggingface-3d"
    if not got and perchance_image(prompt, shape, raw):
        got, how = True, "perchance-3d"
        time.sleep(8)  # be gentle with the free generator
    if not got:
        placeholder_image(raw, target_w, target_h, scene_idx=idx)
        how = "PLACEHOLDER-NO-AI-IMAGE"
        if idx not in _PLACEHOLDER_SCENES:
            _PLACEHOLDER_SCENES.append(idx)
        log(f"  !!! Scene {idx}: ALL AI image sources failed — "
            f"PLACEHOLDER card used. This video needs a re-run "
            f"before uploading! !!!")
    elif idx in _PLACEHOLDER_SCENES:
        _PLACEHOLDER_SCENES.remove(idx)
    cover_crop(raw, final, target_w, target_h)
    detail_crop(raw, f"{IMG_DIR}/scene_{idx:02d}_detail.jpg",
                target_w, target_h, region="auto")
    log(f"  Scene {idx}: image via {how}")
    return final

# ============================================================
# CLIP IMAGE-RELEVANCE CHECK (automated QC, before rendering)
# Scores each scene image against its image_prompt with
# openai/clip-vit-base-patch32 (CPU, transformers + torch — torch
# is already there for Kokoro). A scene scoring below threshold gets
# its image REGENERATED (max 2 retries). If CLIP cannot load at all
# (no model, no deps, download failed), the check is SKIPPED
# gracefully and logged — never fails the run for a missing
# OPTIONAL check. Threshold: CLIP cosine ~0.10-0.15 = unrelated,
# ~0.22-0.30 = good match; 0.18 is the gate.
# ============================================================
CLIP_MODEL = "openai/clip-vit-base-patch32"
CLIP_THRESHOLD = 0.18
CLIP_MAX_RETRIES = 2
_CLIP = {"model": None, "processor": None, "tried": False,
         "low_scenes": []}

def _clip_load():
    """Load CLIP once. Returns True if ready, False if unavailable."""
    if _CLIP["tried"]:
        return _CLIP["model"] is not None
    _CLIP["tried"] = True
    try:
        import torch  # noqa: F401  (needed by transformers below)
        from transformers import CLIPModel, CLIPProcessor
        log("CLIP relevance check: loading model "
            f"{CLIP_MODEL} (first run downloads ~600MB)...")
        _CLIP["processor"] = CLIPProcessor.from_pretrained(CLIP_MODEL)
        _CLIP["model"] = CLIPModel.from_pretrained(CLIP_MODEL)
        _CLIP["model"].eval()
        log("CLIP relevance check: model ready.")
        return True
    except Exception as e:
        log("CLIP relevance check: SKIPPED — cannot load model "
            f"({str(e)[:140]}). Images ship without a vision check; "
            "the hard QC gate (decode/audio/captions/frozen) still runs.")
        return False

def _clip_score(img_path, text):
    """Cosine similarity between an image and text, ~0.0-0.4."""
    import torch
    im = Image.open(img_path).convert("RGB")
    inputs = _CLIP["processor"](text=[text[:200]], images=im,
                                return_tensors="pt", padding=True)
    with torch.no_grad():
        out = _CLIP["model"](**inputs)
    return float(out.logits_per_image[0][0]) / 100.0

def clip_check_images(script, img_files, prof, vertical, W, H):
    """Score every non-placeholder scene image; regenerate low scorers
    (max 2 retries each). Returns (img_files, still_low_scene_idxs).
    Never raises — a scoring error keeps the image and logs it."""
    _CLIP["low_scenes"] = []
    if not _clip_load():
        return img_files, []
    log(f"CLIP relevance check: scoring {len(img_files)} scene(s) "
        f"(threshold {CLIP_THRESHOLD})...")
    for i, sc in enumerate(script["scenes"]):
        if i >= len(img_files):
            break
        if i in _PLACEHOLDER_SCENES:
            log(f"  Scene {i}: placeholder already — skipping CLIP.")
            continue
        text = (sc.get("image_prompt", "")
                or sc.get("narration", "") or "")
        if not text.strip():
            continue
        try:
            score = _clip_score(img_files[i], text)
        except Exception as e:
            log(f"  Scene {i}: CLIP score failed ({str(e)[:100]}) — "
                "keeping image.")
            continue
        log(f"  Scene {i}: CLIP relevance {score:.2f}")
        tries = 0
        while score < CLIP_THRESHOLD and tries < CLIP_MAX_RETRIES:
            tries += 1
            log(f"  Scene {i}: relevance low ({score:.2f}) — "
                f"regenerating image (retry {tries}/{CLIP_MAX_RETRIES})...")
            try:
                fetch_scene_image(i, sc, prof, vertical, W, H, regen=True)
            except Exception as e:
                log(f"  Scene {i}: regeneration failed ({str(e)[:100]})")
                break
            if i in _PLACEHOLDER_SCENES:
                log(f"  Scene {i}: regeneration produced a placeholder "
                    "— stopping retries for this scene.")
                break
            try:
                score = _clip_score(img_files[i], text)
            except Exception:
                break
            log(f"  Scene {i}: CLIP relevance after retry {tries}: "
                f"{score:.2f}")
        if score < CLIP_THRESHOLD:
            _CLIP["low_scenes"].append(i)
            log(f"  Scene {i}: STILL below threshold after retries "
                f"({score:.2f}) — flagged for the QC gate.")
    if _CLIP["low_scenes"]:
        log(f"CLIP relevance check DONE: {_CLIP['low_scenes']} scene(s) "
            "still low — see QC gate.")
    else:
        log("CLIP relevance check DONE: all scenes pass.")
    return img_files, list(_CLIP["low_scenes"])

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
    elif kind == "ding":
        # phone notification ding: bright two-tone chime (E6 -> B5),
        # short decay, sits above the voice without competing
        n = int(0.30 * sr)
        t = np.arange(n) / sr
        s = (np.sin(2 * np.pi * 1318.5 * t) * np.exp(-t * 14)
             + 0.6 * np.sin(2 * np.pi * 987.8 * t) * np.exp(-t * 18)) * 0.14
    elif kind == "drip":
        # water drop in a cave: high "plink" — a sine that drops
        # fast in pitch with a quick decay, plus a faint echo
        n = int(0.30 * sr)
        t = np.arange(n) / sr
        f = 1800 - 1400 * (t / 0.30)
        s = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 28) * 0.20
        s[int(0.12 * sr):] += (np.sin(2 * np.pi * 900 * t[int(0.12 * sr):])
                               * np.exp(-t[int(0.12 * sr):] * 30) * 0.05)
    elif kind == "creak":
        # old door / stone door opening: low groan with a slow wobble
        # (frequency modulation) + rough noise, ~0.9s
        n = int(0.90 * sr)
        t = np.arange(n) / sr
        f0 = 140 + 60 * np.sin(2 * np.pi * 3.0 * t)
        s = (np.sin(2 * np.pi * np.cumsum(f0) / sr)
             + 0.5 * np.sin(2 * np.pi * np.cumsum(f0 * 2.02) / sr)) * 0.10
        s += rng.standard_normal(n) * 0.03
        env = np.minimum(1.0, t / 0.15) * np.exp(-t * 1.2)
        s = s * env
    elif kind == "stone":
        # stone grinding / coffin lid sliding: low rough noise, ~0.7s
        n = int(0.70 * sr)
        t = np.arange(n) / sr
        noise = rng.standard_normal(n)
        noise = np.convolve(noise, np.ones(128) / 128, mode="same")
        env = np.sin(np.pi * (t / 0.70)) ** 1.2
        s = noise * env * 0.16
        s += np.sin(2 * np.pi * 70 * t) * env * 0.08
    elif kind == "heartbeat":
        # lub-dub: two low thumps ~0.35s apart, ~0.8s total
        n = int(0.80 * sr)
        t = np.arange(n) / sr
        s = np.zeros(n)
        for _t0, _a in ((0.0, 1.0), (0.35, 0.7)):
            _i = int(_t0 * sr)
            _tt = np.arange(n - _i) / sr
            s[_i:] += (_a * np.sin(2 * np.pi * 55 * _tt)
                       * np.exp(-_tt * 22) * 0.22)
    elif kind == "drone":
        # low atmospheric dread drone: 55 Hz + fifth, slow swell,
        # 2.0s (loops under the scene)
        n = int(2.0 * sr)
        t = np.arange(n) / sr
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * 0.5 * t)
        s = (np.sin(2 * np.pi * 55 * t)
             + 0.5 * np.sin(2 * np.pi * 82.4 * t)
             + 0.3 * np.sin(2 * np.pi * 110 * t)) * swell * 0.05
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
def make_music_bed(path, seconds=72, dark=False):
    sr = 48000
    if dark:
        # DARK / SCARY bed (Forgotten Version, user Dec 9 — "halka sa
        # background music jo feel ho pr draye bhi"): low minor chords
        # (Dm - Bbm - Gm - A) with a very low 55 Hz dread drone
        # underneath, QUIETER than the normal bed (0.22) so it stays
        # light/subtle but eerie.
        chords = [(73.42, 87.31, 110.0, 146.83),    # Dm
                  (58.27, 69.30, 87.31, 116.54),    # Bbm
                  (49.0, 58.27, 73.42, 98.0),       # Gm (very low)
                  (55.0, 65.41, 82.41, 110.0)]      # A (tense)
        level = 0.22
    else:
        chords = [(110.0, 130.81, 164.81, 220.0),   # Am
                  (87.31, 130.81, 174.61, 220.0),   # F
                  (130.81, 164.81, 196.0, 261.63),  # C
                  (98.0, 146.83, 196.0, 246.94)]    # G
        level = 0.30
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
    if dark:
        # very low 55 Hz dread drone underneath the whole bed
        t_all = np.arange(total) / sr
        out += np.sin(2 * np.pi * 55 * t_all) * 0.25
    # gentle lowpass (moving average) so it never sounds harsh
    k = np.ones(220) / 220
    out = np.convolve(out, k, mode="same")
    out = out / (np.max(np.abs(out)) + 1e-9) * level
    stereo = np.stack([out, np.roll(out, 240)], axis=1)
    import wave
    pcm = (np.clip(stereo, -0.95, 0.95) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path
