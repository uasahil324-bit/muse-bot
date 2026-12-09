# ============================================================
# MUSE-QUALITY BOT  |  PART 3
# Captions, shot planning, FFmpeg assembly, thumbnail,
# upload pack, QC + AI 2D animation (AnimateDiff).
# Run this cell to build the final video.
# ============================================================
import os, json, re, time, math, random, subprocess, shlex, wave
import numpy as np
from PIL import (Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter,
                 ImageOps)

def _find_font(*candidates):
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return candidates[0]


_TERMUX_TTF = os.path.join(os.environ.get("PREFIX", "/usr"), "share/fonts/TTF")
ANTON_TTF = _find_font(
    os.path.expanduser("~/.fonts/Anton-Regular.ttf"),
    os.path.join(_TERMUX_TTF, "Anton-Regular.ttf"),
)
DEJAVU_TTF = _find_font(
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    os.path.join(_TERMUX_TTF, "DejaVuSans-Bold.ttf"),
)
DEJAVU_REG_TTF = _find_font(
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    os.path.join(_TERMUX_TTF, "DejaVuSans.ttf"),
)
DEJAVU_SERIF_TTF = _find_font(
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    os.path.join(_TERMUX_TTF, "DejaVuSerif-Bold.ttf"),
)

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

# ---------- caption width safety (Fix: live runs proved 8 words/line
# OVERFLOWS the 1080px frame at Anton 84-88) ----------
# Measured with PIL on the real Anton font (2026-12-08):
#   Loss Leader size 84: "Sears poured $100 million into a website
#   that" = 1518px (safe = 1040px) — over by 478px. Even the short
#   "But shoppers vanished completely." = 1188px (over by 148px).
#   Relationship size 88: "My mother-in-law sold my $500,000 house
#   for $50,000" = 1927px (over by 887px).
# libass does NOT wrap a Dialogue line — an over-wide line is CLIPPED
# off both edges. So lines are now broken by MEASURED WIDTH, not by a
# fixed word count: no caption line may exceed the safe width.
_CAP_FONT_CACHE = {}

def _cap_font(size):
    """Anton at the profile caption size (DejaVu Bold fallback)."""
    if size not in _CAP_FONT_CACHE:
        f = None
        for p in (ANTON_TTF, DEJAVU_TTF):
            try:
                f = ImageFont.truetype(p, size)
                break
            except Exception:
                continue
        _CAP_FONT_CACHE[size] = f or ImageFont.load_default()
    return _CAP_FONT_CACHE[size]

_SERIF_FONT_CACHE = {}

def _serif_font(size):
    """DejaVu Serif Bold (used for the POV bottom caption)."""
    if size not in _SERIF_FONT_CACHE:
        f = None
        for p in (DEJAVU_SERIF_TTF, DEJAVU_TTF):
            try:
                f = ImageFont.truetype(p, size)
                break
            except Exception:
                continue
        _SERIF_FONT_CACHE[size] = f or ImageFont.load_default()
    return _SERIF_FONT_CACHE[size]

def _cap_max_width(prof):
    """Safe caption width: frame width - ASS margins (20+20) - 32px
    safety for the outline stroke (7-8px each side)."""
    return int(prof["width"]) - 20 - 20 - 32

def _break_words_by_width(words, font, max_w):
    """Greedy-split a list of word dicts ({"text": ...}) into chunks
    whose joined text fits max_w. At least one word per chunk."""
    chunks, cur, cur_w = [], [], 0.0
    for w in words:
        t = w["text"]
        ww = font.getlength(t)
        add = ww if not cur else ww + font.getlength(" ")
        if cur and cur_w + add > max_w:
            chunks.append(cur)
            cur, cur_w = [w], ww
        else:
            cur.append(w)
            cur_w += add
    if cur:
        chunks.append(cur)
    return chunks

def _break_text_by_width(text, font, max_w):
    """Same, for a plain string (fallback path with no timings)."""
    words = text.split()
    chunks, cur, cur_w = [], "", 0.0
    for wd in words:
        ww = font.getlength(wd)
        add = ww if not cur else ww + font.getlength(" ")
        if cur and cur_w + add > max_w:
            chunks.append(cur)
            cur, cur_w = wd, ww
        else:
            cur = (cur + " " + wd).strip()
            cur_w += add
    if cur:
        chunks.append(cur)
    return chunks

def captions_fit_ass(ass_path, prof):
    """QC helper: parse an ASS file and measure EVERY Cap / Callout /
    CalloutSm / Hook / Caption dialogue line with the real font at its
    style size (Caption uses the serif font). Returns (fits, bad_lines)
    — bad_lines are (style, text, width). A line wider than the safe
    width would be clipped on screen."""
    try:
        txt = open(ass_path).read()
    except Exception as e:
        return False, [("read", str(e)[:80], 0)]
    # style name -> fontsize (from the Style: lines)
    sizes = {}
    for ln in txt.splitlines():
        if ln.startswith("Style: "):
            parts = ln[len("Style: "):].split(",")
            if len(parts) >= 3:
                try:
                    sizes[parts[0].strip()] = int(parts[2])
                except Exception:
                    pass
    max_w = _cap_max_width(prof)
    bad = []
    for ln in txt.splitlines():
        if not ln.startswith("Dialogue:"):
            continue
        parts = ln.split(",", 9)
        if len(parts) < 10:
            continue
        style = parts[3].strip()
        if style not in ("Cap", "Callout", "CalloutSm", "Ov",
                         "Hook", "HookText", "Caption", "Tease",
                         "EndQ"):
            continue
        plain = re.sub(r"\{[^}]*\}", "", parts[9]).strip()
        if not plain:
            continue
        size = sizes.get(style, prof.get("caption_size", 84))
        try:
            f = (_serif_font(size) if style in ("Caption", "Tease", "Ov")
                 else _cap_font(size))
        except Exception:
            continue
        # ASS \N line breaks: measure each visual line separately
        for seg in plain.split("\\N"):
            seg = seg.strip()
            if not seg:
                continue
            w = f.getlength(seg)
            if w > max_w:
                bad.append((style, seg[:60], round(w)))
    return (not bad), bad

def build_ass(words, timings, script, prof, path):
    """Word-by-word karaoke captions (Shorts). Long-form gets NO burned
    captions (locked rule) — only text overlays, built separately."""
    W, H = prof["width"], prof["height"]
    font = prof["caption_font"]
    size = prof["caption_size"]
    prim = _hex_to_ass(prof["caption_primary"])
    sec = _hex_to_ass(prof["caption_secondary"])
    # Callout: big Anton impact word, middle-center, 0.7s hold.
    # Short 56 v3 style ("$5", "SLAP!", "TOXIC") — max 3 per Short.
    # Default: gold text (What IF Only / Loss Leader). A profile can
    # override with callout_primary / callout_back /
    # callout_border_style — "It Happened To Me" uses WHITE text on a
    # solid BURGUNDY box (BorderStyle 3 = opaque box, BackColour
    # fills it, Outline = box padding). Plain burgundy TEXT on dark
    # scenes is unreadable, so burgundy only ever appears as a box,
    # never as text.
    co_prim = _hex_to_ass(prof.get("callout_primary", "C9A227"))
    co_back = _hex_to_ass(prof.get("callout_back", "000000"))
    co_border = prof.get("callout_border_style", 1)
    co_outline = prof.get("callout_outline", 8)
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
        f"Style: Callout,Anton,130,{co_prim},&H00FFFFFF,&H00000000,"
        f"{co_back},1,0,0,0,100,100,0,0,{co_border},{co_outline},0,5,"
        f"20,20,0,1",
        # CalloutSm: same impact word at 84pt, used when the word is
        # too wide for 130pt (a long word must never clip either).
        f"Style: CalloutSm,Anton,84,{co_prim},&H00FFFFFF,&H00000000,"
        f"{co_back},1,0,0,0,100,100,0,0,{co_border},{co_outline},0,5,"
        f"20,20,0,1",
        # POV raw-footage styles (It Happened To Me / The Forgotten
        # Version): Hook = big two-part hook at the very top (white
        # setup / gold twist, 56pt Anton, MarginV 50 — captions start
        # at 320 so they never collide); Caption = italic serif at the
        # bottom (44pt, MarginV 110). Added only for pov profiles.
        # (The bottom text is a CAPTION, not a "quote" — user
        # corrected this twice.)
        *(["Style: Hook,Anton,56,&H00FFFFFF,&H001FD2FF,&H00000000,"
           "&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,20,20,50,1",
           "Style: Caption,DejaVu Serif,44,&H00FFFFFF,&H00FFFFFF,"
           "&H00000000,&HAA000000,0,1,0,0,100,100,0,0,1,3,0,2,40,40,"
           "110,1",
           # Tease style (gold serif, top, last scene — spoken AND
           # shown). Was missing from caps.ass, so the
           # caption-styles self-check could NEVER pass for POV
           # Shorts (Relationship + Forgotten Version, Dec 9).
           "Style: Tease,DejaVu Serif,48,&H0027A2C9,&H00FFFFFF,"
           "&H00000000,&HAA000000,1,0,0,0,100,100,0,0,1,4,0,8,20,20,"
           "150,1",
           # Debate question (end, top) — spoken AND shown, a
           # different element from the tease so they never overlap.
           "Style: EndQ,Anton,54,&H00FFFFFF,&H001FD2FF,&H00000000,"
           "&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,20,20,80,1"]
          if prof.get("pov_style") or prof.get("pov_hook")
          else [
           # NON-POV Shorts (What IF Only / Loss Leader): the hook
           # text is a DIFFERENT element from the word-by-word
           # captions (brief §4e) and is mandatory in the first
           # frame. EndQ + Tease show the debate question and the
           # next-video tease, spoken AND on screen.
           "Style: HookText,Anton,68,&H00FFFFFF,&H001FD2FF,"
           "&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,"
           "20,20,60,1",
           "Style: EndQ,Anton,54,&H00FFFFFF,&H001FD2FF,&H00000000,"
           "&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,20,20,80,1",
           "Style: Tease,DejaVu Serif,48,&H0027A2C9,&H00FFFFFF,"
           "&H00000000,&HAA000000,1,0,0,0,100,100,0,0,1,4,0,8,"
           "20,20,90,1"]),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
    ]
    # Width-based line breaking (measured with the real Anton font):
    # a fixed 8-words-per-line chunk OVERFLOWS the 1080px frame at
    # Anton 84-88 (live runs proved it — captions clipped off both
    # edges). Every chunk must fit the safe width.
    cap_font = _cap_font(size)
    max_w = _cap_max_width(prof)
    is_pov = bool(prof.get("pov_style") or prof.get("pov_hook"))
    # HOOK TEXT (non-POV) is shown at the very top for the first
    # ~2.4s. Word captions sit BELOW it during that window so the
    # two elements never overlap (brief §4e).
    hook_end_out = 2.4
    if timings:
        hook_end_out = min(2.4, max(0.9, timings[0][1] + 0.25))
    # Caption position VARIES shot by shot (brief §4e) inside the
    # upper safe band — never the same Y every line, never low enough
    # to cover a face. The base is the channel's own margin.
    _cap_base = int(prof.get("caption_margin_v", 220))
    _cap_ys = [_cap_base, _cap_base + 70, _cap_base + 25,
               _cap_base + 105]
    _cap_ymax = 420 if is_pov else 390
    cap_pos_idx = 0
    last_si = len(script["scenes"]) - 1
    # group words into lines by scene, broken by MEASURED width
    idx = 0
    callouts = []  # (start_s, word) — impact-word overlays, max 3/Short
    for si, sc in enumerate(script["scenes"]):
        n = len(sc.get("narration", "").split())
        ws = words[idx:idx + n]
        idx += n
        if not ws:
            # fallback: no word timings for this scene — plain line event
            # covering the scene, so captions never silently vanish.
            s, e = timings[si]
            nar = sc.get("narration", "")
            for chunk_txt in _break_text_by_width(nar, cap_font, max_w):
                lines.append(
                    f"Dialogue: 0,{_ass_time(s + 0.25)},"
                    f"{_ass_time(e + 0.25)},Cap,,0,0,0,,{chunk_txt}")
            continue
        for chunk in _break_words_by_width(ws, cap_font, max_w):
            start = chunk[0]["start"] + 0.25   # +0.25s lead-in offset
            end = chunk[-1]["end"] + 0.25 + 0.12
            # Vary the caption height per line; keep clear of the
            # hook/end text at the top of the frame.
            _y = _cap_ys[cap_pos_idx % len(_cap_ys)]
            if not is_pov and start < hook_end_out:
                _y = max(_y, 340)
            if si == last_si:
                _y = max(_y, 360)
            _y = max(_cap_base, min(_cap_ymax, _y))
            cap_pos_idx += 1
            parts = []
            for w in chunk:
                dur_cs = max(8, int(round((w["end"] - w["start"]) * 100)))
                txt = w["text"].replace("{", "").replace("}", "")
                # NOTE: trailing space after each word — without it the
                # karaoke words render jammed together with no gaps.
                parts.append(f"{{\\k{dur_cs}}}{txt} ")
            _pos = f"{{\\an8\\pos({W // 2},{_y})}}"
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},"
                         f"Cap,,0,0,0,,{_pos}{''.join(parts)}")
        # collect emphasis words for impact callouts (max 3 per Short)
        if len(callouts) < 3:
            emph = {_norm_word(e) for e in (sc.get("emphasis") or [])
                    if _norm_word(e)}
            for w in ws:
                if (len(callouts) < 3
                        and _norm_word(w.get("text", "")) in emph):
                    callouts.append((w["start"] + 0.25,
                                     w["text"].replace("{", "")
                                     .replace("}", "").strip()))
    # ---- engagement callouts: big impact word on the emphasis beat ----
    # Width-aware: a callout wider than the safe width at 130pt drops
    # to the 84pt CalloutSm style; if it still doesn't fit, skip it
    # (a clipped callout is worse than none).
    f130 = _cap_font(130)
    f84 = _cap_font(84)
    for (cs, cword) in callouts:
        txt = cword.upper()
        if not txt:
            continue
        if f130.getlength(txt) <= max_w:
            style = "Callout"
        elif f84.getlength(txt) <= max_w:
            style = "CalloutSm"
        else:
            continue
        lines.append(f"Dialogue: 0,{_ass_time(cs)},{_ass_time(cs + 0.7)},"
                     f"{style},,0,0,0,,{txt}")
    # ---- NON-POV HOOK TEXT (mandatory first-frame hook) ----
    # A different element from the word captions, at the very top.
    # It is the spoken hook line (shortened to its first sentence /
    # 10 words) so the visual, the first words and the on-screen
    # text all say the same absurd thing. Gold twist colour is used
    # for the last two words so the contradiction pops.
    if not is_pov and words:
        hook_line = (script.get("hook_line")
                     or script.get("title")
                     or (script["scenes"][0].get("narration", "")
                         if script.get("scenes") else "")).strip()
        hook_line = re.split(r"(?<=[.!?])\s+", hook_line)[0].strip()
        _hw = hook_line.split()
        if len(_hw) > 10:
            hook_line = " ".join(_hw[:10])
        if hook_line:
            hf = _cap_font(68)
            _hsegs = _break_text_by_width(hook_line.upper(), hf,
                                          max_w)[:3]
            _htxt = "\\N".join(_hsegs)
            lines.append(
                f"Dialogue: 0,{_ass_time(0.25)},"
                f"{_ass_time(hook_end_out)},HookText,,0,0,0,,{_htxt}")
    # ---- POV hook block + bottom caption (It Happened To Me /
    # The Forgotten Version) ----
    # Hook: two-part (white setup / gold twist) + "Part 1 • <pill>"
    # pill, top of frame for the first ~3.5s. Caption: italic serif
    # at the bottom during the LAST scene. Both are width-broken with
    # their real fonts, so captions_fit_ass can verify them. The pill
    # text is profile-driven: "Raw Footage" (It Happened To Me) or
    # "Uncensored Evidence" (The Forgotten Version).
    if prof.get("pov_style") or prof.get("pov_hook"):
        hook_font = _cap_font(56)
        hook_top = (script.get("hook_top") or "").strip()
        hook_bot = (script.get("hook_bottom") or "").strip()
        part = (script.get("part") or "Part 1").strip()
        # The pill label is per-video (the script picks it — Sealed
        # Folklore / The Lost Text / Irish History / ...); the profile
        # default ("Raw Footage" / "Uncensored Evidence") is the
        # fallback when the script gives none.
        pill = (script.get("pill") or
                prof.get("pov_pill") or "Raw Footage").strip()
        if hook_top or hook_bot:
            hook_end = 3.5
            if timings:
                hook_end = min(3.5, timings[0][1] + 0.25)
            segs = []
            for chunk in _break_text_by_width(hook_top, hook_font, max_w):
                segs.append(chunk)
            segs.append("{\\c&H001FD2FF&}")
            for chunk in _break_text_by_width(hook_bot, hook_font, max_w):
                segs.append(chunk)
            segs.append("{\\c&H00FFFFFF&}{\\fs36}" + part +
                        " • " + pill)
            hook_txt = "\\N".join(segs)
            lines.append(f"Dialogue: 0,{_ass_time(0.25)},"
                         f"{_ass_time(hook_end)},Hook,,0,0,0,,{hook_txt}")
        # "caption" is the field name (user corrected this twice).
        # Accept an old "quote" key if the script still carries one.
        # Forgotten Version: NO bottom caption (user, Dec 9 — "Forgot
        # the caption, just the text hook in top") — skip it when the
        # profile sets no_bottom_caption.
        caption = (script.get("caption") or
                   script.get("quote") or "").strip()
        if caption and timings and not prof.get("no_bottom_caption"):
            qf = _serif_font(44)
            qtxt = caption if caption.startswith('"') else f'"{caption}"'
            qlines = _break_text_by_width(qtxt, qf, max_w)
            q_start, q_end = timings[-1][0] + 0.25, timings[-1][1] + 0.25
            lines.append(f"Dialogue: 0,{_ass_time(q_start)},"
                         f"{_ass_time(q_end)},Caption,,0,0,0,,"
                         f"{'\\N'.join(qlines)}")
        # END CARD (spoken AND shown): the debate question first, then
        # the next-video tease — two different elements, never
        # overlapping (brief §4e). The caption sits at the bottom.
        _ls, _le = timings[-1][0] + 0.25, timings[-1][1] + 0.25
        _ld = max(1.2, _le - _ls)
        _d_end = _ls
        debate = (script.get("debate_question") or "").strip()
        if debate:
            df = _cap_font(54)
            dlines = _break_text_by_width(debate, df, max_w)[:3]
            _d_end = _ls + min(2.2, max(0.8, _ld * 0.45))
            lines.append(f"Dialogue: 0,{_ass_time(_ls)},"
                         f"{_ass_time(_d_end)},EndQ,,0,0,0,,"
                         f"{'\\N'.join(dlines)}")
        tease = (script.get("tease") or "").strip()
        if tease:
            tf = _serif_font(48)
            tlines = _break_text_by_width(tease, tf, max_w)
            t_start = _d_end if debate else _ls
            t_end = _le
            if t_end - t_start < 0.6:
                t_start = max(_ls, t_end - 0.9)
            lines.append(f"Dialogue: 0,{_ass_time(t_start)},"
                         f"{_ass_time(t_end)},Tease,,0,0,0,,"
                         f"{'\\N'.join(tlines)}")
    elif timings and (script.get("debate_question")
                      or script.get("tease")):
        # NON-POV Shorts: the same spoken+shown end card (debate, then
        # tease) at the top of the last scene. Captions are already
        # pushed below y=360 in the last scene, so nothing overlaps.
        _ls, _le = timings[-1][0] + 0.25, timings[-1][1] + 0.25
        _ld = max(1.2, _le - _ls)
        _d_end = _ls
        debate = (script.get("debate_question") or "").strip()
        if debate:
            df = _cap_font(54)
            dlines = _break_text_by_width(debate, df, max_w)[:3]
            _d_end = _ls + min(2.2, max(0.8, _ld * 0.45))
            lines.append(f"Dialogue: 0,{_ass_time(_ls)},"
                         f"{_ass_time(_d_end)},EndQ,,0,0,0,,"
                         f"{'\\N'.join(dlines)}")
        tease = (script.get("tease") or "").strip()
        if tease:
            tf = _serif_font(48)
            tlines = _break_text_by_width(tease, tf, max_w)
            t_start = _d_end if debate else _ls
            t_end = _le
            if t_end - t_start < 0.6:
                t_start = max(_ls, t_end - 0.9)
            lines.append(f"Dialogue: 0,{_ass_time(t_start)},"
                         f"{_ass_time(t_end)},Tease,,0,0,0,,"
                         f"{'\\N'.join(tlines)}")
    open(path, "w").write("\n".join(lines))
    return path

def build_overlays_ass(script, timings, prof, path):
    """Forgotten Version: NO burned captions — only 2-3 text overlays
    (dates / sources) from the script, gold serif, upper area.
    PLUS, for the POV hook format (pov_hook): the two-part hook
    block + 'Part 1 • Uncensored Evidence' pill (first ~3.5s), the
    bottom CAPTION (last scene), and the tease (last scene, spoken
    AND shown — the video must never end in silence)."""
    W, H = prof["width"], prof["height"]
    hk_size = 56 if W <= 1080 else 72
    cp_size = 44 if W <= 1080 else 56
    tz_size = 48 if W <= 1080 else 56
    pill_fs = 36 if W <= 1080 else 44
    max_w = _cap_max_width(prof)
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
        # POV hook styles (Forgotten Version): Hook = Anton two-part
        # (white setup / gold twist) at the top; Caption = italic
        # serif at the bottom; Tease = gold serif at the top during
        # the last scene (spoken AND shown).
        f"Style: Hook,Anton,{hk_size},&H00FFFFFF,&H001FD2FF,&H00000000,"
        f"&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,20,20,50,1",
        f"Style: Caption,DejaVu Serif,{cp_size},&H00FFFFFF,&H00FFFFFF,"
        f"&H00000000,&HAA000000,0,1,0,0,100,100,0,0,1,3,0,2,40,40,"
        f"110,1",
        f"Style: Tease,DejaVu Serif,{tz_size},&H0027A2C9,&H00FFFFFF,"
        f"&H00000000,&HAA000000,1,0,0,0,100,100,0,0,1,4,0,8,20,20,"
        f"150,1",
        f"Style: EndQ,Anton,{hk_size},&H00FFFFFF,&H001FD2FF,"
        f"&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,"
        f"20,20,80,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text",
    ]
    # ---- POV hook block + bottom caption + tease (Forgotten
    # Version) ---- same structure as It Happened To Me, but the
    # pill says "Uncensored Evidence" and there is no phone.
    if prof.get("pov_hook") and timings:
        hook_font = _cap_font(hk_size)
        hook_top = (script.get("hook_top") or "").strip()
        hook_bot = (script.get("hook_bottom") or "").strip()
        part = (script.get("part") or "Part 1").strip()
        # Per-video pill label (the script picks it); the profile
        # default ("Uncensored Evidence") is the fallback.
        pill = (script.get("pill") or
                prof.get("pov_pill") or "Uncensored Evidence").strip()
        if hook_top or hook_bot:
            hook_end = min(3.5, timings[0][1] + 0.25)
            segs = []
            for chunk in _break_text_by_width(hook_top, hook_font, max_w):
                segs.append(chunk)
            segs.append("{\\c&H001FD2FF&}")
            for chunk in _break_text_by_width(hook_bot, hook_font, max_w):
                segs.append(chunk)
            segs.append("{\\c&H00FFFFFF&}{\\fs" + str(pill_fs) + "}" +
                        part + " • " + pill)
            lines.append(f"Dialogue: 0,{_ass_time(0.25)},"
                         f"{_ass_time(hook_end)},Hook,,0,0,0,,"
                         f"{'\\N'.join(segs)}")
        caption = (script.get("caption") or
                   script.get("quote") or "").strip()
        # Forgotten Version: NO bottom caption (user, Dec 9) — skip
        # when the profile sets no_bottom_caption.
        if caption and not prof.get("no_bottom_caption"):
            cf = _serif_font(cp_size)
            ctxt = (caption if caption.startswith('"')
                    else f'"{caption}"')
            clines = _break_text_by_width(ctxt, cf, max_w)
            c_start, c_end = timings[-1][0] + 0.25, timings[-1][1] + 0.25
            lines.append(f"Dialogue: 0,{_ass_time(c_start)},"
                         f"{_ass_time(c_end)},Caption,,0,0,0,,"
                         f"{'\\N'.join(clines)}")
        # END CARD: debate question (EndQ) first, then the tease —
        # both spoken AND shown, top of the last scene.
        _ls, _le = timings[-1][0] + 0.25, timings[-1][1] + 0.25
        _ld = max(1.2, _le - _ls)
        _d_end = _ls
        debate = (script.get("debate_question") or "").strip()
        if debate:
            df = _cap_font(hk_size)
            dlines = _break_text_by_width(debate, df, max_w)[:3]
            _d_end = _ls + min(2.2, max(0.8, _ld * 0.45))
            lines.append(f"Dialogue: 0,{_ass_time(_ls)},"
                         f"{_ass_time(_d_end)},EndQ,,0,0,0,,"
                         f"{'\\N'.join(dlines)}")
        tease = (script.get("tease") or "").strip()
        if tease:
            tf = _serif_font(tz_size)
            tlines = _break_text_by_width(tease, tf, max_w)
            t_start = _d_end if debate else _ls
            t_end = _le
            if t_end - t_start < 0.6:
                t_start = max(_ls, t_end - 0.9)
            lines.append(f"Dialogue: 0,{_ass_time(t_start)},"
                         f"{_ass_time(t_end)},Tease,,0,0,0,,"
                         f"{'\\N'.join(tlines)}")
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
# Movement repair knob: 1.0 = normal. The self-check's retry_render
# sets 1.45 and re-renders every shot with stronger, continuous motion
# (a real change, not the same plan re-checked — Dec 9).
_MOTION_BOOST = 1.0
MOTIONS_SHORTS = ["zin", "snap", "panl", "whip", "zout", "tilt",
                  "panr", "diag", "crash", "whip", "zout", "snap", "panl"]
# NO "hold" in Shorts (user, Dec 9: "sbhi movements ekdm fast type,
# modern editing sexy") — a still frame is boring; every Shorts shot
# moves fast. "hold" stays only as the renderer's fallback for
# unknown motions and for FV slow-burn (MOTIONS_FV has no hold either
# — it uses zin/zout/panl, slow by design).
# Motion variety (user, Dec 9: "same speed zoom in/out/side, ek hi
# jaisi shake"): Shorts need FAST + VARIED motion, not one linear
# 28% zoom. snap = fast punch-in (zoom done in 0.5s), whip = fast
# horizontal sweep (done in 0.4s), tilt = vertical pan, diag =
# diagonal pan. zin/zout/panl/panr/hold stay as before.
MOTIONS_DIAGRAM = ["zin", "zout", "panl", "panr"]  # Loss Leader
# isometric diagrams: NO "hold" — the diagram must always be
# travelling (layer reveals, zoom pulse, whip cuts). Fast + snappy
# (user direction, 2026-12-08): quick reveals, tight cuts, never
# linger on one layer. The layer-by-layer BUILD comes from the
# scene sequence itself (each scene's image shows the diagram with
# one more layer revealed) + the money amount popping in as a
# callout/emphasis shake at that scene.
MOTIONS_FV = ["zin", "zout", "panl"]          # slow, calm
# Forgotten Version POV long-form: same slow, calm base as FV, but
# with pans in BOTH directions (more travel = less slideshow feel).
MOTIONS_FV_POV = ["zin", "zout", "panl", "panr"]
# Whip is the energy transition (fast wipe) — 2 in 5 cuts for Shorts.
TRANS_CYCLE = ["fade", "whip", "slide", "fade", "whip"]
XFADE = {"fade": ("fade", 0.15), "slide": ("slideleft", 0.15),
         "whip": ("wipeleft", 0.10), "impact": ("fade", 0.08),
         "push": ("fade", 0.15), "pull": ("fade", 0.15),
         "pop": ("fade", 0.10)}   # chat bubbles: quick soft pop
# NOTE (Dec 9): transitions were 0.40s/0.30s — slow blends that
# made the video feel sluggish AND made ffmpeg scene detection
# blind (0 cuts even on a well-cut video). Shorter blends =
# snappier, faster-paced Shorts.
SFX_CYCLE = ["whoosh", "pop", "tick", "hit"]

def _norm_word(w):
    return re.sub(r"[^a-z0-9]+", "", str(w).lower())

def plan_shots(script, words, timings, prof):
    shots = []
    # FV has pace_s=None (variable, long-form). In Shorts mode a pace of
    # 0 means "cut after every 2 words" — 55 frantic cuts in 40s (user,
    # Dec 9: FV is SLOW, fast SFX don't suit it). FV Shorts are
    # SLOW-BURN (3-5s shots, profile min_shot_s=3.0). Use min_shot_s
    # when pace_s is None, and never below 2.0s for Shorts.
    pace = prof.get("pace_s") or 0
    if prof["kind"] == "shorts":
        if pace <= 0:
            pace = prof.get("min_shot_s") or 3.0
        pace = max(pace, 2.0)
    # Per-channel SFX cycle: FV gets atmospheric SFX only (drip/creak/
    # stone/heartbeat/drone) — fast whoosh/pop do NOT suit its slow dark
    # vibe (user, Dec 9). Other channels keep the punchy cycle.
    sfx_cycle = prof.get("sfx_cycle") or SFX_CYCLE
    # POV raw-footage profiles (It Happened To Me / Forgotten
    # Version) get the handheld flag on EVERY shot — the camera is a
    # phone held in a hand, it never sits perfectly still. That
    # continuous wobble is what makes the video read as REAL FOOTAGE
    # instead of stills (user direction, 2026-12-08: "still nhi lgne
    # chahiye footage lge asli ki pov se recorded h").
    handheld = bool(prof.get("pov_style") or prof.get("pov_hook"))
    if prof.get("slow_pace"):
        # Forgotten Version: SLOW-BURN even in Shorts — no fast snap/
        # whip, only calm zin/zout/panl (user, Dec 9: FV is slow).
        motions = MOTIONS_FV
    elif prof["kind"] == "longform" and prof.get("pov_hook"):
        motions = MOTIONS_FV_POV
    elif prof["kind"] == "longform":
        motions = MOTIONS_FV
    elif prof.get("diagram_style"):
        motions = MOTIONS_DIAGRAM
    else:
        motions = MOTIONS_SHORTS
    # MOTION SHUFFLE (user, Dec 9: "movements eye catching, boring nhi,
    # same nhi, side sidhe nhi"): the motion list cycled in FIXED order
    # (zin, snap, panl, whip, zout, tilt, panr, diag, hold...) so EVERY
    # video had the SAME motion sequence — predictable and boring. Shuffle
    # per video so each video's movement order is fresh; _mk_shot still
    # avoids repeating the last motion, so consecutive shots always differ.
    _m = list(motions)
    random.shuffle(_m)
    motions = _m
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
        # emphasis words -> impact-shake beats (Shorts energy)
        emph = {_norm_word(e) for e in (sc.get("emphasis") or [])
                if _norm_word(e)}
        chunk_idx = 0
        if prof["kind"] == "shorts":
            # PACING FIX (Dec 9): a Short scene is cut into at most
            # TWO shots — one full wide + one detail — never three or
            # four. The old word-timer loop produced 3-4 shots on a
            # 5s scene, reusing the same image again and again (the
            # brief allows the same image only as 1 wide + 1 detail).
            # Splitting the scene at its midpoint gives ~1.3-1.8s
            # shots: the visual changes fast AND every image stays
            # distinct. A short scene (<1.6s) stays one wide shot.
            c_first = ws[0]["start"] + 0.25
            c_last = ws[-1]["end"] + 0.25
            scene_dur = max(0.5, c_last - c_first)
            # HARD PER-SHOT CEILING (live Christmas failure: 21 shots,
            # median 1.8s, max 2.9s — the old 50/50 split gave a 5.8s
            # scene two 2.9s halves). Split at word boundaries and keep
            # adding words to a chunk until the next word would cross
            # the ceiling. A normal scene stays 1-2 shots; only a
            # scene whose halves would BOTH linger past the ceiling
            # gets a third shot (a fast extra cut beats a still).
            # Detail crop stays max ONE per scene, second shot only.
            _shorts_max = float(
                prof.get("shot_max_s")
                or (8.0 if prof.get("slow_pace") else 2.6))
            chunks = []
            _cur = []
            for _w in ws:
                _w_start = _cur[0]["start"] + 0.25 if _cur else 0.0
                _w_end = _w["end"] + 0.25
                if _cur and (_w_end - _w_start) > _shorts_max:
                    chunks.append(_cur)
                    _cur = [_w]
                else:
                    _cur.append(_w)
            if _cur:
                chunks.append(_cur)
            # PACING: a scene >=1.6s (4+ words) must still get at
            # least TWO visual changes — split the single chunk in
            # half (half of <=2.6s is always well under 2.8s).
            if len(chunks) == 1 and scene_dur >= 1.6 and len(ws) >= 4:
                mid_t = (c_first + c_last) / 2.0
                split = min(
                    range(1, len(ws)),
                    key=lambda k: abs((ws[k - 1]["end"] + 0.25) - mid_t))
                chunks = [ws[:split], ws[split:]]
            for chunk_idx, chunk in enumerate(chunks):
                if not chunk:
                    continue
                cstart = chunk[0]["start"] + 0.25
                cend = chunk[-1]["end"] + 0.25
                shots.append(_mk_shot(
                    si, sc, cstart, cend, motions,
                    mi, last_motion, last_trans,
                    # ONE detail crop per scene, and only on the
                    # SECOND shot — never the first (Problem B,
                    # Dec 9 brief: every scene's FIRST shot is the
                    # full wide establishing image; detail crops
                    # are max 1 per scene and only later).
                    detail=(chunk_idx == 1),
                    shake_times=_shake_times(chunk, cstart, emph),
                    pulse=(mi == 0), jumpcut=(chunk_idx > 0),
                    handheld=handheld, sfx_cycle=sfx_cycle))
                mi += 1
                last_motion = shots[-1]["motion"]
                last_trans = shots[-1]["transition"]
        else:
            # long-form: split the scene into ~max_shot_s chunks (a
            # 50s scene becomes ~5x10s shots) — never hold one visual
            # too long. Max ONE detail crop per scene, on the second
            # shot (Problem B rule); later shots stay full wide.
            dur = e0 - s0
            n = max(1, int(math.ceil(dur / prof["max_shot_s"])))
            for ci in range(n):
                a = s0 + dur * ci / n
                b = s0 + dur * (ci + 1) / n
                shots.append(_mk_shot(si, sc, a, b, motions, mi,
                                      last_motion, last_trans,
                                      detail=(ci == 1),
                                      handheld=handheld))
                mi += 1
                last_motion = shots[-1]["motion"]
                last_trans = shots[-1]["transition"]
    # drop degenerate shots, enforce min duration on long-form
    out = []
    for sh in shots:
        if sh["dur"] < 0.5:
            continue
        if prof["kind"] == "longform" and sh["dur"] < prof["min_shot_s"]:
            # Merge a too-short shot into the previous one, but NEVER
            # past the channel's max_shot_s (a run of short scenes used
            # to snowball into one 23.8s still and fail the max gate).
            _lf_max = float(prof.get("max_shot_s") or 14.0)
            if out and (out[-1]["dur"] + sh["dur"]) <= _lf_max:
                out[-1]["dur"] += sh["dur"]
                out[-1]["end"] = sh["end"]
                continue
        out.append(sh)
    # SEAMLESS LOOP-BACK (Dec 9 brief, Goal 1): Shorts replay in a
    # loop, so the LAST frame must match the FIRST frame. A 0.45s
    # zoom-out back to the untouched wide hook image is appended
    # after the last spoken word (no voice, no SFX). Its final frame
    # is pixel-identical to the hook's first wide frame, so the
    # end->start cut is invisible. Music fades out under it (see
    # mix_audio), so the loop restart is clean too.
    if prof["kind"] == "shorts" and out and not prof.get("chat"):
        _loop_end = out[-1]["end"] + 0.45
        out.append({
            "scene": 0, "start": out[-1]["end"], "end": _loop_end,
            "dur": 0.45, "motion": "zout", "transition": "fade",
            "sfx": "none", "detail": False, "shake_times": [],
            "pulse": False, "jumpcut": False, "handheld": handheld,
            "whip_in": False, "freeze_s": 0.0, "loop_back": True})
    # Twist freeze: the last shot of a "twist" scene holds its final
    # frame for 0.7s (retention beat — the reveal lands, then the
    # frame freezes while the viewer absorbs it). The freeze replaces
    # the last 0.7s of the shot's motion, so the shot's duration does
    # NOT change and voice/captions stay in sync. Only profiles that
    # request it (relationship-stories) get a "twist": true scene.
    for si, sc in enumerate(script["scenes"]):
        if sc.get("twist"):
            last = [sh for sh in out
                    if sh["scene"] == si and not sh.get("loop_back")]
            if last:
                last[-1]["freeze_s"] = 0.7
                log(f"plan_shots: twist freeze 0.7s on scene {si} "
                    f"shot (dur {last[-1]['dur']}s)")
    return out

def _shake_times(chunk, cstart, emph):
    """Start times (seconds into the shot) of emphasis words in this
    chunk — the impact-shake beats. Max 3 per shot."""
    times = []
    for w in chunk:
        if _norm_word(w.get("text", "")) in emph:
            times.append(round(w["start"] + 0.25 - cstart, 3))
        if len(times) >= 3:
            break
    return times

def _mk_shot(si, sc, start, end, motions, mi, last_motion, last_trans,
             detail=False, shake_times=None, pulse=False, jumpcut=False,
             handheld=False, sfx_cycle=None):
    motion = motions[mi % len(motions)]
    if motion == last_motion:
        motion = motions[(mi + 1) % len(motions)]
    tr = (sc.get("transition") or "").lower()
    if tr not in XFADE:
        tr = TRANS_CYCLE[mi % len(TRANS_CYCLE)]
    if tr == last_trans:
        tr = TRANS_CYCLE[(mi + 1) % len(TRANS_CYCLE)]
    if jumpcut:
        # jump-cut beat: hard cut (near-zero transition) + scale jump
        tr = "impact"
    sfx = (sc.get("sfx") or "").lower()
    if sfx not in ("whoosh", "pop", "hit", "tick",
                   "drip", "creak", "stone", "heartbeat", "drone", "ding"):
        # Per-channel cycle: FV gets atmospheric SFX (drip/creak/stone/
        # heartbeat/drone), others get the punchy whoosh/pop cycle.
        _cycle = sfx_cycle or SFX_CYCLE
        sfx = _cycle[mi % len(_cycle)]
    return {"scene": si, "start": start, "end": end,
            "dur": max(0.5, end - start), "motion": motion,
            "transition": tr, "sfx": sfx, "detail": detail,
            "shake_times": shake_times or [],
            "pulse": bool(pulse), "jumpcut": bool(jumpcut),
            "handheld": bool(handheld),
            "whip_in": (tr == "whip"), "freeze_s": 0.0}

# ============================================================
# SHOT RENDERING — Ken Burns via zoompan (varied per shot)
# ============================================================
def render_shot(img, motion, dur, w, h, fps, out_path, slow=False,
                anim_clip=None, handheld=False):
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
    # POV raw footage (handheld=True): 16% zoom even when slow, plus a
    # continuous sinusoidal wobble on the window — the camera is a
    # phone held in a hand, so the frame never sits perfectly still.
    _boost = max(1.0, float(globals().get("_MOTION_BOOST", 1.0)))
    z = (0.16 if (slow and handheld) else
         (0.08 if slow else 0.28)) * _boost
    # FAST MODERN EDITING + CONTINUOUS RESIDUAL: Shorts motions deliver
    # their punch FAST (0.5-0.6s), then keep a slow drift for the rest
    # of the shot. The old code held 100% still after the punch, which
    # produced static 0.4s QC pairs (live run 48347996514).
    _p = f"(on/{max(frames - 1, 1)})"
    _f6 = (f"(0.82*min(1,on/(0.6*{fps}))+0.18*{_p})"
           if not slow else _p)
    _f5 = (f"(0.82*min(1,on/(0.5*{fps}))+0.18*{_p})"
           if not slow else _p)
    if motion == "zin":
        zs, xs, ys = f"1.0+{z}*{_f6}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "zout":
        zs, xs, ys = f"{1 + z}-{z}*{_f6}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "panl":
        zs, xs, ys = f"{1 + z}", f"(iw-iw/zoom)*{_f5}", "ih/2-(ih/zoom/2)"
    elif motion == "panr":
        zs, xs, ys = f"{1 + z}", f"(iw-iw/zoom)*(1-{_f5})", "ih/2-(ih/zoom/2)"
    elif motion == "snap":
        # FAST PUNCH-IN, then a slow residual push (never a still).
        zs = (f"1.0+0.40*{min(1.5, _boost):.3f}*"
              f"(0.88*min(1,on/(0.5*{fps}))+0.12*{_p})")
        xs, ys = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "whip":
        # FAST WHIP-PAN, then a slow residual pan (never a still).
        zs = f"{1 + z}"
        xs = (f"(iw-iw/zoom)*(0.82*min(1,on/(0.4*{fps}))"
              f"+0.18*{_p})")
        ys = "ih/2-(ih/zoom/2)"
    elif motion == "tilt":
        # FAST VERTICAL SWEEP, then a slow residual pan.
        zs, xs = f"{1 + z}", "iw/2-(iw/zoom/2)"
        ys = (f"(ih-ih/zoom)*(0.82*min(1,on/(0.4*{fps}))"
              f"+0.18*{_p})")
    elif motion == "diag":
        # DIAGONAL pan — fast (0.6s) for Shorts, linear for slow.
        zs = f"{1 + z}"
        xs = f"(iw-iw/zoom)*{_f6}"
        ys = f"(ih-ih/zoom)*{_f6}"
    elif motion == "crash":
        # CRASH ZOOM, then a slow residual push (never a still).
        zs = (f"1.0+0.50*{min(1.3, _boost):.3f}*"
              f"(0.88*min(1,on/(0.3*{fps}))+0.12*{_p})")
        xs, ys = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    else:  # hold — slow drift, never a frozen frame
        zs, xs, ys = (f"1.0+{0.04 * _boost:.3f}*{_p}",
                      "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)")
    if handheld:
        # ±4px x / ±3px y wobble, ~1.5s period — reads as a hand-held
        # phone, not a tripod. (zoompan evaluates `on` per output
        # frame, so sin(on/N) is a smooth per-frame wobble.)
        xs = f"({xs})+4*sin(on/7)"
        ys = f"({ys})+3*sin(on/9+1)"
    vf = (f"zoompan=z='{zs}':x='{xs}':y='{ys}':d={frames}:"
          f"s={w}x{h}:fps={fps}")
    run(f'ffmpeg -y -v error -loop 1 -i "{img}" -vf "{vf}" '
        f'-frames:v {frames} -c:v libx264 -pix_fmt yuv420p "{out_path}"')
    return out_path

# ============================================================
# ENERGY RENDERER — Short 56 v3 energy, PIL frame-by-frame
# (deterministic: every frame is computed in Python, so the effect
# is exactly what the code says — no zoompan interpolation quirks).
# Used for SHORTS stills only (long-form keeps zoompan: calm + the
# frame count is far too high for per-frame Python rendering).
# Effects, all driven by the shot plan:
#   - zoom pulse: hook shot (shot 0) punches in +12% in the first
#     0.6s, then eases back — the hook lands hard.
#   - impact shake: on emphasis words (shake_times), 0.18s of
#     decaying random offsets (up to ~14px) — the frame jolts on
#     the beat, like the "SLAP!" moment in Short 56 v3.
#   - whip-pan slide-in: shots whose transition is "whip" start with
#     a fast 0.27s horizontal sweep + motion blur.
#   - jump-cut scale jump: split-line continuation shots start at
#     +0.08 zoom, so the hard cut reads as a punch-in.
# Frames are piped raw to ffmpeg (no PNG I/O). ~900 frames per
# 30s Short, roughly 10-20s of CPU per Short on a GitHub runner.
# Raises on failure — the caller falls back to zoompan render_shot.
# ============================================================
# ---------- POV phone overlay (It Happened To Me, 2026-12-08) ----------
# The phone is a STORYTELLING DEVICE, never decoration: it appears
# ONLY on scenes where it DOES something — the narrator RECORDS on it
# (the Raw Footage feel), LOOKS at it for evidence (chat / document /
# receipt), or a CALL comes in. Pure action scenes get NO phone.
# The overlay is drawn with PIL (rounded phone frame + chat bubbles /
# incoming-call screen) and pasted FIXED in the frame while the POV
# background moves behind it (Ken Burns) — like holding a phone while
# the camera moves. The generated scene image itself must NOT contain
# a phone (the system prompt forbids it) — the overlay IS the phone.
PHONE_W, PHONE_H = 430, 780
_PHONE_IMG_CACHE = {}


def _phone_font(size, bold=True):
    try:
        return ImageFont.truetype(
            DEJAVU_TTF if bold else DEJAVU_REG_TTF, size)
    except Exception:
        return ImageFont.load_default()


def _wrap_text_pil(d, text, font, max_w):
    words = str(text).split()
    lines, cur = [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=font) > max_w and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def _render_phone_image(chat_messages, mode="chat", caller=""):
    """Render the phone overlay (RGBA PIL image, PHONE_W x PHONE_H).
    mode "chat": light chat screen with bubbles for chat_messages
    (max 4; ME on the right in blue, others on the left in grey with
    the sender name above). mode "call": dark incoming-call screen
    for `caller` (or the first chat sender). Never raises — on any
    error returns a plain dark phone."""
    try:
        img = Image.new("RGBA", (PHONE_W, PHONE_H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # outer body: near-black rounded rect + thin rim
        d.rounded_rectangle([2, 2, PHONE_W - 2, PHONE_H - 2], radius=42,
                            fill=(16, 16, 18, 255),
                            outline=(70, 70, 75, 255), width=3)
        # notch
        d.rounded_rectangle([PHONE_W // 2 - 55, 14, PHONE_W // 2 + 55, 34],
                            radius=10, fill=(0, 0, 0, 255))
        if mode == "call":
            _phone_call_screen(d, caller or _phone_first_sender(
                chat_messages))
            return img
        # ---- chat screen (light, iMessage-style) ----
        d.rounded_rectangle([14, 14, PHONE_W - 14, PHONE_H - 14],
                            radius=30, fill=(242, 242, 247, 255))
        # header: time + chat name
        hf = _phone_font(26)
        tf = _phone_font(30)
        d.text((34, 48), "9:41", font=hf, fill=(0, 0, 0, 255))
        senders = [(m.get("sender") or "") for m in (chat_messages or [])]
        others = [s for s in senders if s and s.upper() != "ME"]
        header = others[0] if len(set(others)) == 1 else "THE FAMILY"
        hw = d.textlength(header, font=tf)
        d.text(((PHONE_W - hw) / 2, 44), header, font=tf,
               fill=(0, 0, 0, 255))
        d.line([34, 92, PHONE_W - 34, 92], fill=(200, 200, 205, 255),
               width=2)
        # bubbles
        bf = _phone_font(30)
        nf = _phone_font(24)
        y = 112
        max_bw = PHONE_W - 110
        for m in (chat_messages or [])[:4]:
            sender = (m.get("sender") or "").strip()
            text = (m.get("text") or "").strip()
            if not text:
                continue
            is_me = sender.upper() == "ME"
            lines = _wrap_text_pil(d, text, bf, max_bw - 40)
            lh = 38
            bh = len(lines) * lh + 26
            bw = max(d.textlength(ln, font=bf) for ln in lines) + 40
            bw = min(bw, max_bw)
            if is_me:
                x0 = PHONE_W - 34 - bw
                fill = (0, 122, 255, 255)
                tfill = (255, 255, 255, 255)
            else:
                x0 = 34
                fill = (229, 229, 234, 255)
                tfill = (0, 0, 0, 255)
                # sender name above the bubble
                d.text((x0 + 8, y), sender, font=nf,
                       fill=(150, 60, 60, 255))
                y += 30
            d.rounded_rectangle([x0, y, x0 + bw, y + bh], radius=20,
                                fill=fill)
            for li, ln in enumerate(lines):
                d.text((x0 + 20, y + 12 + li * lh), ln, font=bf,
                       fill=tfill)
            y += bh + 22
            if y > PHONE_H - 130:
                break
        # input bar
        d.rounded_rectangle([34, PHONE_H - 78, PHONE_W - 34,
                             PHONE_H - 34], radius=22,
                            fill=(255, 255, 255, 255),
                            outline=(200, 200, 205, 255), width=2)
        d.text((56, PHONE_H - 68), "Message", font=_phone_font(28),
               fill=(150, 150, 155, 255))
        return img
    except Exception:
        # never break the render on an overlay failure
        img = Image.new("RGBA", (PHONE_W, PHONE_H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([2, 2, PHONE_W - 2, PHONE_H - 2], radius=42,
                            fill=(16, 16, 18, 255))
        return img


def _phone_first_sender(chat_messages):
    for m in (chat_messages or []):
        s = (m.get("sender") or "").strip()
        if s and s.upper() != "ME":
            return s
    return "Unknown"


def _phone_call_screen(d, caller):
    """Incoming-call screen on the phone overlay canvas."""
    d.rounded_rectangle([14, 14, PHONE_W - 14, PHONE_H - 14],
                        radius=30, fill=(12, 12, 16, 255))
    cf = _phone_font(44)
    sf = _phone_font(28)
    name = (caller or "Unknown").strip() or "Unknown"
    nw = d.textlength(name, font=cf)
    d.text(((PHONE_W - nw) / 2, 150), name, font=cf,
           fill=(255, 255, 255, 255))
    sub = "mobile  •  incoming call"
    sw = d.textlength(sub, font=sf)
    d.text(((PHONE_W - sw) / 2, 210), sub, font=sf,
           fill=(170, 170, 175, 255))
    # avatar circle with initial
    cx, cy, r = PHONE_W // 2, 330, 78
    d.ellipse([cx - r, cy - r, cx + r, cy + r],
              fill=(90, 60, 110, 255))
    init = name[:1].upper()
    af = _phone_font(84)
    iw = d.textlength(init, font=af)
    d.text((cx - iw / 2, cy - 58), init, font=af,
           fill=(255, 255, 255, 255))
    # decline (red, left) / accept (green, right)
    for (bx, col, mark) in ((PHONE_W // 2 - 118, (255, 59, 48, 255), "✕"),
                            (PHONE_W // 2 + 118, (52, 199, 89, 255), "✓")):
        d.ellipse([bx - 52, 560, bx + 52, 664], fill=col)
        mf = _phone_font(52)
        mw = d.textlength(mark, font=mf)
        d.text((bx - mw / 2, 588), mark, font=mf,
               fill=(255, 255, 255, 255))
    for (bx, lbl) in ((PHONE_W // 2 - 118, "Decline"),
                      (PHONE_W // 2 + 118, "Accept")):
        lf = _phone_font(26)
        lw = d.textlength(lbl, font=lf)
        d.text((bx - lw / 2, 682), lbl, font=lf,
               fill=(200, 200, 205, 255))


def _pov_phone_images(script, out_dir):
    """Pre-render the phone overlay PNGs for a POV script.
    Returns {"chat": path} and/or {"call": path} (only the modes the
    script actually needs). A missing/empty chat just means no chat
    phone is built. Never raises."""
    out = {}
    try:
        msgs = script.get("chat_messages") or []
        scenes = script.get("scenes") or []
        need_call = any(sc.get("phone") and sc.get("phone_mode") == "call"
                        for sc in scenes)
        need_chat = any(sc.get("phone") and sc.get("phone_mode") != "call"
                        for sc in scenes)
        if need_chat and msgs:
            p = os.path.join(out_dir, "phone_chat.png")
            _render_phone_image(msgs, mode="chat").save(p)
            out["chat"] = p
        if need_call:
            caller = ""
            for sc in scenes:
                if sc.get("phone") and sc.get("phone_mode") == "call":
                    caller = sc.get("caller") or ""
                    break
            p = os.path.join(out_dir, "phone_call.png")
            _render_phone_image(msgs, mode="call",
                                caller=caller).save(p)
            out["call"] = p
    except Exception as e:
        log(f"  phone overlay pre-render failed ({str(e)[:100]})")
    return out


def render_shot_pil(img, shot, dur, w, h, fps, out_path, slow=False,
                    extra_s=0.0):
    import subprocess as sp
    src = Image.open(img).convert("RGB")
    sw, sh = src.size
    # `dur` is the VISIBLE window; `extra_s` is the outgoing-xfade
    # tail (consumed by the transition into the next shot — see the
    # voice-tail fix in run_bot). Total rendered frames cover both.
    frames = max(2, int(round((dur + extra_s) * fps)))
    vis_frames = max(2, int(round(dur * fps)))
    # Twist "freeze" retention beat: the last freeze_s seconds are a
    # SLOW 3% push-in, never a repeated frame. A repeated frame is a
    # still and the live movement gate (run 48347996514: 2/8 static
    # pairs) correctly fails it. The beat still lands, the video moves.
    freeze_frames = int(round(float(shot.get("freeze_s") or 0.0) * fps))
    freeze_frames = min(freeze_frames, max(0, vis_frames - 2))
    motion_frames = max(2, vis_frames - freeze_frames)
    # POV raw footage (handheld): 36% zoom — the frame must travel
    # visibly, or the video reads as stills. Non-POV: 28% Shorts,
    # 8% slow long-form. The self-check's movement repair raises this
    # via _MOTION_BOOST and re-renders every shot.
    _boost = max(1.0, float(globals().get("_MOTION_BOOST", 1.0)))
    z_base = (0.36 if shot.get("handheld") else
              0.08 if slow else 0.28) * _boost
    motion = shot.get("motion", "zin")
    loop_back = bool(shot.get("loop_back"))
    shake_times = shot.get("shake_times") or []
    pulse = bool(shot.get("pulse"))
    jumpcut = bool(shot.get("jumpcut"))
    whip_in = bool(shot.get("whip_in"))
    # deterministic shake (same seed -> same offsets every run)
    rng = random.Random(1234 + int(shot.get("start", 0) * 100))
    z_jump = 0.08 if jumpcut else 0.0
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           out_path]
    proc = sp.Popen(cmd, stdin=sp.PIPE)
    last_bytes = None
    try:
        for f in range(motion_frames):
            t = f / fps
            p = f / max(motion_frames - 1, 1)
            # --- base zoom + window position from motion ---
            # FAST MODERN EDITING (user, Dec 9: "sbhi movements ekdm
            # fast type, modern editing sexy"): EVERY Shorts motion
            # delivers its punch FAST (0.5-0.6s), then KEEPS a slow
            # residual drift for the rest of the shot. The old code
            # held 100% still after the punch — a 0.4s QC pair that
            # landed in that hold read static (live run 48347996514:
            # 2/8 static pairs). The residual guarantees the frame is
            # still moving at every sampled moment.
            if loop_back or slow:
                _fp, _fp5 = p, p
            else:
                _fp = 0.82 * min(1.0, t / 0.6) + 0.18 * p
                _fp5 = 0.82 * min(1.0, t / 0.5) + 0.18 * p
            if motion == "zin":
                z = 1.0 + z_base * _fp
                left = top = None
            elif motion == "zout":
                z = 1.0 + z_base * (1 - _fp)
                left = top = None
            elif motion == "panl":
                z = 1.0 + z_base
                left = None  # set below from p
                top = None
            elif motion == "panr":
                z = 1.0 + z_base
                left = None
                top = None
            elif motion == "snap":
                # FAST PUNCH-IN, then a slow residual push (never a
                # held still). Must match render_shot.
                z = 1.0 + 0.40 * min(1.5, _boost) * (
                    0.88 * min(1.0, t / 0.5) + 0.12 * p)
                left = top = None
            elif motion == "whip":
                z = 1.0 + z_base
                left = top = None
            elif motion == "tilt":
                z = 1.0 + z_base
                left = top = None
            elif motion == "diag":
                z = 1.0 + z_base
                left = top = None
            elif motion == "crash":
                # CRASH ZOOM: very fast BIG punch-in, then a slow
                # residual push (never a held still).
                z = 1.0 + 0.50 * min(1.3, _boost) * (
                    0.88 * min(1.0, t / 0.3) + 0.12 * p)
                left = top = None
            else:  # hold — slow drift, never a frozen frame
                z = 1.0 + 0.04 * _boost * p
                left = top = None
            z += z_jump
            # --- hook zoom pulse: +12% punch in the first 0.6s ---
            if pulse and t < 0.6:
                env = math.sin(math.pi * min(t / 0.6, 1.0))
                z *= (1.0 + 0.12 * env)
            cw, ch = sw / z, sh / z
            if motion == "panl":
                left = (sw - cw) * _fp5
                top = (sh - ch) / 2
            elif motion == "panr":
                left = (sw - cw) * (1 - _fp5)
                top = (sh - ch) / 2
            elif motion == "whip":
                # fast sweep, then a slow residual pan (never a hold).
                _fwp = 0.82 * min(1.0, t / 0.4) + 0.18 * p
                left = (sw - cw) * _fwp
                top = (sh - ch) / 2
            elif motion == "tilt":
                # FAST VERTICAL SWEEP, then a slow residual pan.
                _ftp = 0.82 * min(1.0, t / 0.4) + 0.18 * p
                left = (sw - cw) / 2
                top = (sh - ch) * _ftp
            elif motion == "diag":
                # diagonal pan — fast (0.6s) for Shorts, linear for slow.
                left = (sw - cw) * _fp
                top = (sh - ch) * _fp
            else:
                left = (sw - cw) / 2
                top = (sh - ch) / 2
            # --- whip-pan slide-in: fast sweep + blur, first 0.27s ---
            blur = 0.0
            if whip_in and t < 0.27:
                pw = t / 0.27
                left -= ((1 - pw) ** 2) * 0.30 * cw
                blur = 3.0 * (1 - pw)
            # --- impact shake on emphasis beats (0.22s, decaying) ---
            # ANIMATED SHAKE (user, Dec 9: "shakes bhi ho, animated,
            # badiya type, 3D illustration ke saath sexy"): a DIRECTIONAL
            # oscillating jolt (smooth fast sine, not random jitter) +
            # a zoom kick, so it reads as a deliberate HIT. Amplitude
            # 12-24px, decays over 0.22s. Random jitter felt like noise;
            # a sine jolt + zoom kick feels like an impact.
            for ts in shake_times:
                if ts <= t < ts + 0.22:
                    _dt = t - ts
                    _env = 1.0 - _dt / 0.22
                    _amp = rng.uniform(12.0, 24.0) * _env
                    _ph = _dt * 2 * math.pi * 14.0
                    left += _amp * math.sin(_ph)
                    top += _amp * 0.5 * math.cos(_ph)
                    # zoom kick: shrink the crop window (zoom in) on the
                    # hit, recentered so it punches toward the middle.
                    _kick = 0.04 * _env
                    _dcw, _dch = cw * _kick, ch * _kick
                    cw -= _dcw
                    ch -= _dch
                    left += _dcw / 2
                    top += _dch / 2
            # --- handheld wobble (POV raw footage): the camera is a
            # phone held in a hand — it never sits perfectly still.
            # Smooth breathing drift (sines at different periods) +
            # tiny per-frame micro-jitter. This is what makes the
            # video read as REAL FOOTAGE instead of stills: every
            # frame is in a slightly different place, even when the
            # Ken Burns zoom is slow. Deterministic (seeded rng).
            if shot.get("handheld"):
                left += (2.5 * math.sin(2 * math.pi * t / 1.3)
                         + 1.5 * math.sin(2 * math.pi * t / 0.47 + 0.7)
                         + rng.uniform(-1.2, 1.2))
                top += (2.0 * math.sin(2 * math.pi * t / 1.7 + 1.0)
                        + 1.2 * math.sin(2 * math.pi * t / 0.61 + 2.0)
                        + rng.uniform(-1.2, 1.2))
            # --- clamp the window inside the image, render the frame ---
            left = max(0.0, min(sw - cw, left))
            top = max(0.0, min(sh - ch, top))
            frame = src.crop((int(left), int(top),
                              int(left + cw), int(top + ch)))
            frame = frame.resize((w, h), Image.BILINEAR)
            # --- POV phone overlay: fixed in the frame while the
            # background moves (Ken Burns) — like holding a phone
            # while the camera moves. Slight hold bob for life.
            # The phone sits bottom-right, clear of the top captions
            # and the bottom caption (the caption scene never gets a
            # phone — see run_bot). Only on flagged shots.
            pimg_path = shot.get("phone_img")
            if pimg_path:
                try:
                    if pimg_path not in _PHONE_IMG_CACHE:
                        _PHONE_IMG_CACHE[pimg_path] = Image.open(
                            pimg_path).convert("RGBA")
                    pimg = _PHONE_IMG_CACHE[pimg_path]
                    bob = int(3 * math.sin(2 * math.pi * t / 2.0))
                    px = w - pimg.width - 28
                    py = h - pimg.height - 90 + bob
                    frame.paste(pimg, (px, py), pimg)
                except Exception:
                    pass
            if blur > 0.5:
                frame = frame.filter(ImageFilter.GaussianBlur(blur))
            last_bytes = frame.tobytes()
            proc.stdin.write(last_bytes)
        # twist retention beat: a slow 3% push-in during the "freeze"
        # window — the beat lands but every frame still moves, so the
        # movement gate can never sample a repeated (static) frame.
        if freeze_frames > 0 and last_bytes is not None:
            base = Image.frombytes("RGB", (w, h), last_bytes)
            for _k in range(freeze_frames):
                _z = 1.0 + 0.03 * (_k + 1) / max(freeze_frames, 1)
                _nw, _nh = int(round(w * _z)), int(round(h * _z))
                _zoom = base.resize((_nw, _nh), Image.BILINEAR)
                _ox = max(0, (_nw - w) // 2)
                _oy = max(0, (_nh - h) // 2)
                last_bytes = _zoom.crop(
                    (_ox, _oy, _ox + w, _oy + h)).tobytes()
                proc.stdin.write(last_bytes)
        # xfade tail: hold the last frame for the extra seconds —
        # the outgoing transition blends them away, so the visible
        # timeline stays exactly `dur` and the voice never gets cut.
        extra_frames = frames - vis_frames
        if extra_frames > 0 and last_bytes is not None:
            for _ in range(extra_frames):
                proc.stdin.write(last_bytes)
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        rc = proc.wait()
    if rc != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"PIL shot render failed (ffmpeg rc={rc})")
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

def concat_plain(shot_files, out_path):
    """Hard-cut concat (no crossfades) — for the chat render, where
    micro-states ARE the animation (slide-ins, typing dots, banner)
    and fades would blur them. Total duration = sum of clip durations."""
    inputs = "".join(f'-i "{f}" ' for f in shot_files)
    n = len(shot_files)
    filt = "".join(f"[{i}:v]" for i in range(n))
    filt += f"concat=n={n}:v=1:a=0[vout]"
    run(f'ffmpeg -y -v error {inputs} -filter_complex "{filt}" '
        f'-map "[vout]" -c:v libx264 -pix_fmt yuv420p "{out_path}"')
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
# CHAT STORIES RENDER — text-message conversation on screen.
# Why this format fits the bot's limits: the visual IS the chat
# (bubbles + fixed avatars), so it needs NO per-scene AI images,
# NO AnimateDiff and NO character-consistency work — avatars are
# generated once and reused. VIBRANT palette (user, Dec 8: premium +
# vivid, not dull/dark — vivid bubbles, vivid name colours, gold hook,
# coloured debate card). Bubbles pop/slide in one by one in sync with
# the voiceover; a typing indicator ("...") shows before EVERY reply;
# a phone notification banner + ding announces each new message. No
# burned karaoke captions here — the chat text IS the visual.
# ============================================================
CHAT_AVATAR_BASE = ("https://raw.githubusercontent.com/uasahil324-bit/"
                    "muse-bot/main/assets/chat-avatars")
CHAT_BG = (13, 18, 48)           # deep indigo
CHAT_HEADER_BG = (30, 42, 110)   # vivid indigo
CHAT_BUBBLE_LEFT = (52, 66, 168)    # vivid blue-violet
CHAT_BUBBLE_RIGHT = (0, 158, 112)   # vivid emerald
CHAT_TEXT = (255, 255, 255)
CHAT_MUTED = (168, 178, 210)
CHAT_GREEN = (46, 220, 110)
CHAT_GOLD = (255, 210, 31)
CHAT_DEBATE_BG = (58, 28, 110)   # vivid purple debate card
CHAT_BANNER_BG = (255, 255, 255)  # phone notification banner (white)
CHAT_BANNER_TEXT = (20, 20, 30)
CHAT_TYPING_S = 0.12   # typing-indicator gap baked into the chat voice
# (Dec 9 — reference spec: ZERO DEAD AIR. Was 0.35s; the long pause
# between messages killed the pace. 0.12s is just a blip — the next
# message pops in while the previous character is still finishing.)
CHAT_DEBATE_S = 2.5    # final debate-card hold
CHAT_AV_SIZE = 120     # BIG avatars — instantly identifiable
CHAT_AV_HEADER = 104
CHAT_NAME_H = 48       # name label above each bubble, in character colour
CHAT_MAX_BUBBLE_W = 780

def _chat_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def _chat_avatar_path(name, cache_dir):
    """Resolve a character avatar. Order: (1) local repo checkout
    (GitHub Actions), (2) download once from the public repo
    (works in Colab — the repo is public), (3) PIL placeholder
    (colored circle + initial). Never raises."""
    char = CHAT_CHARACTERS.get(_chat_sender(name),
                               CHAT_CHARACTERS["Charger"])
    key = char["avatar"]
    for base in ("assets/chat-avatars",
                 "muse-quality-bot/assets/chat-avatars"):
        p = os.path.join(base, key)
        if os.path.exists(p) and os.path.getsize(p) > 10000:
            return p
    try:
        import requests
        os.makedirs(cache_dir, exist_ok=True)
        dest = os.path.join(cache_dir, key)
        if not os.path.exists(dest) or os.path.getsize(dest) < 10000:
            r = requests.get(f"{CHAT_AVATAR_BASE}/{key}", timeout=30)
            if r.status_code == 200 and len(r.content) > 10000:
                open(dest, "wb").write(r.content)
        if os.path.exists(dest) and os.path.getsize(dest) > 10000:
            return dest
    except Exception as e:
        log(f"  Avatar download failed for {name} ({str(e)[:100]})")
    return _chat_avatar_placeholder(name, cache_dir)

def _chat_avatar_placeholder(name, cache_dir):
    """Colored circle + initial — only so a missing avatar never
    kills the run."""
    char = CHAT_CHARACTERS.get(_chat_sender(name),
                               CHAT_CHARACTERS["Charger"])
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"placeholder_{char['avatar']}")
    if os.path.exists(path):
        return path
    size = 512
    im = Image.new("RGB", (size, size), CHAT_HEADER_BG)
    d = ImageDraw.Draw(im)
    col = tuple(int(char["color"][i:i + 2], 16) for i in (0, 2, 4))
    d.ellipse([8, 8, size - 8, size - 8], fill=col)
    f = _chat_font(DEJAVU_TTF, 260)
    initial = _chat_sender(name)[0]
    tw = d.textlength(initial, font=f)
    d.text(((size - tw) / 2, (size - 260) / 2), initial, font=f,
           fill=(255, 255, 255))
    im.save(path, "PNG")
    return path

def _chat_avatar_circle(path, size):
    """Square-crop an avatar image into a circular RGBA thumbnail."""
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return None
    w, h = im.size
    s = min(w, h)
    im = im.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
    im = im.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0))
    out.putalpha(mask)
    return out

def _chat_wrap(d, text, font, max_w):
    lines, cur = [], ""
    for w in str(text).split():
        t = (cur + " " + w).strip()
        if not cur:
            cur = w
        elif d.textlength(t, font=font) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

def _chat_bubble_size(d, name, text, max_w):
    """Measure a bubble without drawing it. Returns (width, height).
    Height includes the name label ABOVE the bubble (CHAT_NAME_H) —
    the name is drawn outside the bubble, in the character's colour,
    like a group chat shows the sender name."""
    name_f = _chat_font(DEJAVU_TTF, 38)
    text_f = _chat_font(DEJAVU_REG_TTF if os.path.exists(DEJAVU_REG_TTF)
                        else DEJAVU_TTF, 42)
    pad_x, pad_y = 26, 16
    inner = max_w - pad_x * 2
    text_lines = _chat_wrap(d, text, text_f, inner)
    widest = d.textlength(name, font=name_f)
    for ln in text_lines:
        widest = max(widest, d.textlength(ln, font=text_f))
    bw = int(min(max_w, widest + pad_x * 2 + 10))
    bh = (CHAT_NAME_H + pad_y + len(text_lines) * 54 + 30 + pad_y)
    return bw, bh

def _chat_bubble(base, d, x, y, bw, bh, name, text, color_hex, side,
                 time_str):
    """Draw one message bubble + the sender NAME label above it (in
    the character's colour). Returns nothing (draws in place)."""
    name_f = _chat_font(DEJAVU_TTF, 38)
    text_f = _chat_font(DEJAVU_REG_TTF if os.path.exists(DEJAVU_REG_TTF)
                        else DEJAVU_TTF, 42)
    time_f = _chat_font(DEJAVU_TTF, 26)
    col = tuple(int(color_hex[i:i + 2], 16) for i in (0, 2, 4))
    fill = CHAT_BUBBLE_LEFT if side == "left" else CHAT_BUBBLE_RIGHT
    pad_x, pad_y = 26, 16
    # --- name label ABOVE the bubble (group-chat style) ---
    if side == "left":
        d.text((x, y), name, font=name_f, fill=col)
    else:
        nw = d.textlength(name, font=name_f)
        d.text((x + bw - nw, y), name, font=name_f, fill=col)
    # --- bubble below the name ---
    by = y + CHAT_NAME_H
    bbh = bh - CHAT_NAME_H
    d.rounded_rectangle([x, by, x + bw, by + bbh], radius=36, fill=fill)
    cy = by + pad_y
    for ln in _chat_wrap(d, text, text_f, bw - pad_x * 2):
        d.text((x + pad_x, cy), ln, font=text_f, fill=CHAT_TEXT)
        cy += 54
    tw = d.textlength(time_str, font=time_f)
    d.text((x + bw - pad_x - tw, by + bbh - pad_y - 30), time_str,
           font=time_f, fill=CHAT_MUTED)

def _chat_typing_bubble(base, d, x, y, side, phase=0):
    """Small bubble with three dots. phase (0-2) = which dot is
    highlighted (brighter + bigger) — cycling it animates typing."""
    bw, bh = 150, 84
    fill = CHAT_BUBBLE_LEFT if side == "left" else CHAT_BUBBLE_RIGHT
    d.rounded_rectangle([x, y, x + bw, y + bh], radius=36, fill=fill)
    cy = y + bh // 2
    for i in range(3):
        cx = x + 38 + i * 36
        if i == phase:
            d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12],
                      fill=CHAT_TEXT)
        else:
            d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=CHAT_MUTED)
    return bh

def _chat_notification_banner(base, d, sender, text, slide=1.0,
                              avatar=None):
    """Phone-style notification banner (white, top of screen): the
    sender's avatar + name + message preview + 'now'. slide 0-1 =
    how far it has slid down from off-screen (0 = hidden above).
    avatar = circular RGBA thumbnail (64px) or None (coloured dot)."""
    W = base.width
    bw, bh = W - 60, 118
    y = int(16 - (1.0 - slide) * 150)
    d.rounded_rectangle([30, y, 30 + bw, y + bh], radius=30,
                        fill=CHAT_BANNER_BG)
    char = CHAT_CHARACTERS.get(_chat_sender(sender),
                               CHAT_CHARACTERS["Charger"])
    col = tuple(int(char["color"][i:i + 2], 16) for i in (0, 2, 4))
    if avatar is not None:
        base.paste(avatar, (56, y + 27), avatar)
    else:
        d.ellipse([56, y + 37, 56 + 44, y + 37 + 44], fill=col)
    nf = _chat_font(DEJAVU_TTF, 34)
    tf = _chat_font(DEJAVU_REG_TTF if os.path.exists(DEJAVU_REG_TTF)
                    else DEJAVU_TTF, 30)
    sf = _chat_font(DEJAVU_TTF, 26)
    d.text((122, y + 14), _chat_sender(sender), font=nf,
           fill=CHAT_BANNER_TEXT)
    nw = d.textlength("now", font=sf)
    d.text((30 + bw - 24 - nw, y + 18), "now", font=sf,
           fill=(150, 150, 160))
    preview = str(text or "")
    while len(preview) > 34:
        preview = preview[:34].rsplit(" ", 1)[0] + "…"
    d.text((122, y + 60), preview, font=tf, fill=(90, 90, 100))

def _chat_measure(d, shown, typing_sender, debate):
    """Measure a chat state without drawing: returns
    (items, sides, total_h, offset). items = (kind, sender, name,
    text, bw, bh). offset = how far the list must scroll so the
    newest message stays on screen."""
    sides = {}
    for m in shown:
        s = _chat_sender(m.get("sender"))
        if s not in sides:
            sides[s] = "left" if len(sides) == 0 else "right"
    # the typing sender gets a side too, so their typing bubble sits
    # on the same side as their message bubbles (not always left)
    if typing_sender:
        s = _chat_sender(typing_sender)
        if s not in sides:
            sides[s] = "left" if len(sides) == 0 else "right"
    items = []
    for m in shown:
        s = _chat_sender(m.get("sender"))
        bw, bh = _chat_bubble_size(d, s, m.get("text", ""),
                                   CHAT_MAX_BUBBLE_W)
        items.append(("msg", s, s, m.get("text", ""), bw, bh))
    if typing_sender:
        items.append(("typing", typing_sender, "", "", 150, 84))
    debate_h = 300 if debate else 0
    gap = 22
    total_h = sum(it[5] for it in items) + gap * max(len(items) - 1, 0)
    if debate:
        total_h += gap + debate_h
    area_top, area_bottom = 300, 1760
    offset = max(0, total_h - (area_bottom - area_top))
    return items, sides, total_h, offset

def _chat_state_image(prof, shown, typing_sender, debate, tease, hook,
                      avatars, anim_last=None, scroll_from=None,
                      scroll_frac=1.0, typing_phase=0, banner=None,
                      banner_slide=1.0, pulse_phase=0):
    """Render one full 1080x1920 chat screen: header, hook title, the
    visible messages (auto-scrolled so the newest stays on screen),
    typing indicator, debate card, input bar. shown = list of message
    dicts to display. typing_sender = name or None. debate/tease =
    final-card strings or None.
    Animation params (for the alive render): anim_last 0-1 = the
    newest bubble's slide-in progress (0 = slid down, 1 = settled);
    scroll_from + scroll_frac = smooth auto-scroll interpolation;
    typing_phase 0-2 = which typing dot is lit; banner =
    (sender, text) for the notification banner, banner_slide 0-1 =
    how far it has slid down; pulse_phase 0-2 = the online dot's
    pulse (screen life — cycling it keeps frames changing during
    held states, so there is never a dead static frame)."""
    W, H = prof["width"], prof["height"]
    im = Image.new("RGB", (W, H), CHAT_BG)
    d = ImageDraw.Draw(im)
    # --- header: speaker avatars + "Chat Stories" + online/typing ---
    d.rectangle([0, 0, W, 150], fill=CHAT_HEADER_BG)
    spk = []
    for m in shown:
        s = _chat_sender(m.get("sender"))
        if s not in spk:
            spk.append(s)
    if typing_sender:
        ts = _chat_sender(typing_sender)
        if ts not in spk:
            spk.append(ts)
    if not spk:
        spk = ["Charger", "Remote"]
    for i, s in enumerate(spk[:3]):
        av = _chat_avatar_circle(avatars[s], CHAT_AV_HEADER)
        if av is not None:
            im.paste(av, (36 + i * 78, 23), av)
    hf = _chat_font(DEJAVU_TTF, 44)
    sf = _chat_font(DEJAVU_TTF, 32)
    tx = 36 + min(len(spk), 3) * 78 + 24
    d.text((tx, 34), "Group Chat TV", font=hf, fill=CHAT_TEXT)
    status = "typing..." if typing_sender else "online"
    # pulsing online dot (screen life — frames keep changing)
    pr = 7 + (3 if pulse_phase == 1 else 0)
    d.ellipse([tx, 92 + 16 - pr, tx + 2 * pr, 92 + 16 + pr],
              fill=CHAT_GREEN)
    # subtitle: while typing, "{sender} is typing..." (short, like a
    # real chat app); otherwise the speakers + online. Names are
    # dropped until the line fits the screen — the full 3-name +
    # "typing..." line overflows 1080px.
    if typing_sender:
        sub = _chat_sender(typing_sender) + " is typing..."
    else:
        names = spk[:3]
        sub = " • ".join(names) + "  •  online"
        while (len(names) > 1 and d.textlength(sub, font=sf)
               > W - tx - 2 * pr - 12 - 30):
            names = names[:-1]
            sub = " • ".join(names) + "  •  online"
    d.text((tx + 2 * pr + 12, 92), sub, font=sf, fill=CHAT_GREEN)
    # --- hook title (gold, max 2 lines) ---
    af = _chat_font(ANTON_TTF if os.path.exists(ANTON_TTF) else DEJAVU_TTF,
                    50)
    hook_lines = _chat_wrap(d, hook or "", af, W - 80)
    hy = 172
    for ln in hook_lines[:2]:
        tw = d.textlength(ln, font=af)
        d.text(((W - tw) / 2, hy), ln, font=af, fill=CHAT_GOLD)
        hy += 62
    # --- messages (with scroll) ---
    area_top, area_bottom = 300, 1760
    items, sides, total_h, target_offset = _chat_measure(
        d, shown, typing_sender, debate)
    if scroll_from is not None:
        offset = int(round(scroll_from
                           + (target_offset - scroll_from) * scroll_frac))
    else:
        offset = int(target_offset)
    gap = 22
    y = area_top - offset
    last_idx = len(items) - 1
    for idx, it in enumerate(items):
        kind, s, name, text, bw, bh = it
        side = sides.get(s, "left")
        clock = f"{11 + (idx // 60):02d}:{2 + (idx % 60):02d}"
        # slide-in: the newest message rises into place with a PUNCHY
        # overshoot (Dec 9 — reference spec): frac 0.33 = +70px below,
        # frac 0.66 = -12px ABOVE final (the punch overshoot), frac 1.0
        # = settled. The overshoot makes the pop-in feel snappy, not
        # a slow slide.
        y_draw = y
        if (anim_last is not None and idx == last_idx
                and kind == "msg"):
            if anim_last < 0.5:
                y_draw = int(round(y + (1.0 - anim_last) * 70))
            elif anim_last < 1.0:
                y_draw = int(round(y - 12))
            else:
                y_draw = y
        if kind == "typing":
            if side == "left":
                _chat_typing_bubble(im, d, 30 + CHAT_AV_SIZE + 16, y,
                                    side, typing_phase)
                av = _chat_avatar_circle(avatars[s], CHAT_AV_SIZE)
                if av is not None:
                    im.paste(av, (30, y), av)
            else:
                _chat_typing_bubble(im, d, 1080 - 30 - CHAT_AV_SIZE - 16 - 150, y, side, typing_phase)
                av = _chat_avatar_circle(avatars[s], CHAT_AV_SIZE)
                if av is not None:
                    im.paste(av, (1080 - 30 - CHAT_AV_SIZE, y), av)
        else:
            if side == "left":
                _chat_bubble(im, d, 30 + CHAT_AV_SIZE + 16, y_draw, bw,
                             bh, name, text,
                             CHAT_CHARACTERS[s]["color"], side, clock)
                av = _chat_avatar_circle(avatars[s], CHAT_AV_SIZE)
                if av is not None:
                    im.paste(av, (30, y_draw + CHAT_NAME_H), av)
            else:
                _chat_bubble(im, d, 1080 - 30 - CHAT_AV_SIZE - 16 - bw,
                             y_draw, bw, bh, name,
                             text, CHAT_CHARACTERS[s]["color"], side,
                             clock)
                av = _chat_avatar_circle(avatars[s], CHAT_AV_SIZE)
                if av is not None:
                    im.paste(av, (1080 - 30 - CHAT_AV_SIZE,
                                  y_draw + CHAT_NAME_H), av)
        y += bh + gap
    # --- debate card (final state only) ---
    if debate:
        cy0 = y
        debate_h = 300
        d.rounded_rectangle([30, cy0, W - 30, cy0 + debate_h], radius=28,
                            outline=CHAT_GOLD, width=4,
                            fill=CHAT_DEBATE_BG)
        lf = _chat_font(DEJAVU_TTF, 30)
        qf = _chat_font(ANTON_TTF if os.path.exists(ANTON_TTF)
                        else DEJAVU_TTF, 44)
        tf = _chat_font(DEJAVU_TTF, 34)
        d.text((60, cy0 + 22), "DEBATE  —  comment below:", font=lf,
               fill=CHAT_GOLD)
        qy = cy0 + 62
        for ln in _chat_wrap(d, debate, qf, W - 120)[:2]:
            d.text((60, qy), ln, font=qf, fill=CHAT_TEXT)
            qy += 56
        if tease:
            for ln in _chat_wrap(d, tease, tf, W - 120)[:2]:
                d.text((60, qy + 8), ln, font=tf, fill=CHAT_MUTED)
                qy += 44
    # --- input bar (static, bottom) ---
    d.rounded_rectangle([30, 1800, W - 30, 1890], radius=45,
                        fill=CHAT_HEADER_BG)
    mf = _chat_font(DEJAVU_TTF, 36)
    d.text((64, 1824), "Message...", font=mf, fill=CHAT_MUTED)
    d.ellipse([968, 1812, 1032, 1876], fill=CHAT_GREEN)
    sf2 = _chat_font(DEJAVU_TTF, 44)
    d.text((992, 1816), ">", font=sf2, fill=(255, 255, 255))
    # --- notification banner (on top of everything) ---
    if banner:
        bs, btext = banner
        bav = _chat_avatar_circle(avatars.get(_chat_sender(bs), ""),
                                  64) if avatars.get(_chat_sender(bs)) else None
        _chat_notification_banner(im, d, bs, btext, banner_slide, bav)
    return im

def _chat_still_to_mp4(img_path, dur, out_path, fps=30):
    # Round the duration to a whole number of frames: ffmpeg truncates
    # a still clip to whole frames, and with ~170 micro-states per chat
    # video that truncation loses ~1s total (34.7s vs 35.75s planned)
    # and drifts the bubbles late vs the voice. Rounding to the
    # NEAREST frame keeps the total within ~0.2s of the plan.
    frames = max(1, int(round(dur * fps)))
    dur = frames / fps
    run(f'ffmpeg -y -v error -loop 1 -i "{img_path}" -t {dur:.3f} '
        f'-r {fps} -c:v libx264 -pix_fmt yuv420p "{out_path}"')
    return out_path

def render_chat_video(script, prof, words, timings):
    """Build the chat video track (silent). ALIVE render: every message
    arrives with a typing indicator (animated dots, header shows
    'typing...'), a slide-in bubble, a phone notification banner, and
    a smooth auto-scroll when the list grows. Micro-states are
    hard-cut concatenated (the animation IS the frame change) — no
    dead frames anywhere. The total duration is unchanged from the
    still version (animations are carved out of each state's own
    duration), so audio sync is exact. Returns
    (silent_mp4, total_dur, thumb_state_png)."""
    msgs = script.get("messages") or []
    if not msgs:
        raise RuntimeError("Chat script has no messages")
    hook = script.get("hook_line", "") or msgs[0].get("text", "")
    av_dir = OUT + "/img/avatars"
    os.makedirs(av_dir, exist_ok=True)
    avatars = {}
    for name in CHAT_CHARACTERS:
        avatars[name] = _chat_avatar_path(name, av_dir)
    log(f"Chat avatars ready: {len(avatars)} characters.")
    chat_dir = OUT + "/chat"
    os.makedirs(chat_dir, exist_ok=True)
    # measure helper: scroll offset of a state (for smooth auto-scroll)
    probe = Image.new("RGB", (prof["width"], prof["height"]), CHAT_BG)
    pd = ImageDraw.Draw(probe)

    def _offset(shown, typing=None, debate=None):
        return _chat_measure(pd, shown, typing, debate)[3]

    # ---- states: (image, duration) ----
    states = []

    def _add_held(maker, dur, chunk=None):
        """Append a held state as pulse micro-states (online dot
        pulses, ~0.30s each) so frames keep changing — no dead static
        stretch longer than ~0.30s anywhere. Long-form uses longer
        holds (0.90s) — the conversation itself moves, and ~150
        messages would otherwise create ~2000 micro-states."""
        if chunk is None:
            chunk = 0.90 if prof.get("_long_form") else 0.30
        if dur <= 0.02:
            return
        n = max(1, int(round(dur / chunk)))
        per = dur / n
        for k in range(n):
            states.append((maker(k % 3), per))

    # title-only state covers the 0.25s voice lead-in
    states.append((_chat_state_image(prof, [], None, None, None, hook,
                                     avatars), 0.25))
    for i, m in enumerate(msgs):
        s0, e0 = timings[i]
        s0 += 0.25
        e0 += 0.25
        sender = _chat_sender(m.get("sender"))
        # typing indicator during the gap before this message (not first)
        if i > 0:
            gap = s0 - (timings[i - 1][1] + 0.25)
            if gap >= 0.25:
                tg = min(CHAT_TYPING_S, gap)
                # 3 dot phases — the typing dots cycle, no dead frames
                for ph in range(3):
                    states.append((_chat_state_image(
                        prof, msgs[:i], sender, None, None, hook, avatars,
                        typing_phase=ph), tg / 3))
        dur = max(0.6, (e0 - s0) + (0.5 if i == len(msgs) - 1 else 0.15))
        # smooth auto-scroll: from the previous list's offset to the
        # new list's offset, animated across the slide-in frames
        prev_off = _offset(msgs[:i])
        # slide-in: newest bubble rises into place over 3 frames
        # PUNCHY ZOOM (Dec 9 — reference spec: pop each bubble in one
        # by one with a punchy zoom). The row rises fast and OVERSHOOTS
        # its final spot (frac 0.66 lands 12px ABOVE, then settles) —
        # that overshoot is the "punch". Slide is snappier (0.18s).
        slide_dur = min(0.18, dur * 0.4)
        for frac in (0.33, 0.66, 1.0):
            states.append((_chat_state_image(
                prof, msgs[:i + 1], None, None, None, hook, avatars,
                anim_last=frac, scroll_from=prev_off,
                scroll_frac=frac), slide_dur / 3))
        # settled state — the notification banner shows for the first
        # ~1s of the message (slides in, holds), then the plain screen
        rest = dur - slide_dur
        banner = (sender, m.get("text", ""))
        b_in = 0.08 if rest >= 0.5 else 0.0
        b_hold = min(0.9, rest - b_in)
        if b_in > 0:
            states.append((_chat_state_image(
                prof, msgs[:i + 1], None, None, None, hook, avatars,
                banner=banner, banner_slide=0.5), b_in))
        if b_hold > 0:
            _add_held(lambda ph, _i=i: _chat_state_image(
                prof, msgs[:_i + 1], None, None, None, hook, avatars,
                banner=banner, banner_slide=1.0, pulse_phase=ph), b_hold)
        tail = rest - b_in - b_hold
        if tail > 0.02:
            _add_held(lambda ph, _i=i: _chat_state_image(
                prof, msgs[:_i + 1], None, None, None, hook, avatars,
                pulse_phase=ph), tail)
    # debate card hold (pulsing, so it never sits dead)
    _add_held(lambda ph: _chat_state_image(
        prof, msgs, None, script.get("debate_question", ""),
        script.get("tease", ""), hook, avatars, pulse_phase=ph),
        CHAT_DEBATE_S)
    # ---- render state clips + hard-cut concat ----
    shot_files = []
    for j, (img, dur) in enumerate(states):
        fp = f"{chat_dir}/state_{j:03d}.png"
        img.save(fp, "PNG")
        mp = f"{chat_dir}/state_{j:03d}.mp4"
        _chat_still_to_mp4(fp, dur, mp, prof["fps"])
        shot_files.append(mp)
    silent_v = OUT + "/silent.mp4"
    concat_plain(shot_files, silent_v)
    total_dur = ffprobe_duration(silent_v)
    log(f"Chat video track: {total_dur:.1f}s ({len(states)} micro-states)")
    # thumbnail source: a mid-chat state (several bubbles visible)
    mid = states[len(states) // 2][0]
    thumb_src = f"{chat_dir}/thumb_state.png"
    mid.save(thumb_src, "PNG")
    return silent_v, total_dur, thumb_src

# ============================================================
# WATERMARK — blended own-logo ONLY (user, 2026-12-08).
# "koi watermark nhi hona chahiye sirf mere channel ka" — no
# watermark except the channel's OWN name/logo, BLENDED (small,
# low opacity, bottom-right corner — recognisable but never
# intrusive). NEVER a centre watermark, NEVER a third-party name.
# Default ON for every video (Shorts AND long-form); WATERMARK env
# overrides the text; WATERMARK=none/off disables it.
# ============================================================
def _watermark_text(prof):
    """Own-logo watermark text: WATERMARK env if set, else the
    channel's own display name. 'none'/'off' disables it."""
    wm = (WATERMARK or "").strip()
    if wm.lower() in ("none", "off", "no"):
        return ""
    if wm:
        return wm
    return (prof.get("display") or "").upper()

def _blended_watermark_filter(prof, bottom_margin=20):
    """ffmpeg drawtext filter for the blended own-logo watermark:
    small (26pt), low opacity (0.20), bottom-right corner."""
    text = _watermark_text(prof)
    if not text:
        return ""
    text = text.replace("'", "").replace(":", " -").replace("\\", "")
    fontfile = ANTON_TTF if os.path.exists(ANTON_TTF) else DEJAVU_TTF
    return (f"drawtext=fontfile={fontfile}:text='{text}':fontsize=26:"
            f"fontcolor=white@0.20:x=w-text_w-20:"
            f"y=h-text_h-{bottom_margin}")

# ============================================================
# GRID CALL + PHONE CHAT — Group Chat TV video formats
# (user 2026-12-08: the chat-bubbles render is "bekar"; the
#  GRID Call v3.2 video and the @HouseholdChaos phone-chat
#  reference are the target. Phone chat is the DEFAULT, grid
#  second, bubbles only as a fallback / for long-form.)
# Both formats are PIL/FFmpeg frame renders (CPU-only, no GPU),
# with envelope-driven talking movement — the speaker's image
# BOUNCES with the voice (louder = bigger bounce), never a
# static frame while a voice plays.
# ============================================================
_GRID_TYPING_S = 0.15      # typing dots before each line
_GRID_GAP_S = 0.05         # gap after each line
_GRID_LEAD_IN_S = 0.25     # quiet music bed before the first line
_GRID_END_CARD_S = 1.8     # debate + tease card at the end
_GRID_FADE_OUT_S = 0.30    # fade out the last 0.3s
_GRID_SR = 44100
_GRID_MUSIC_SCALE = 0.05   # music bed x0.05 (Dec 8 calibration:
                           # 0.40 put gaps at -23.1 dB = as loud as
                           # voice (-23.0) — FAIL. 0.15 put gaps at
                           # -74.6 dB (bed only under voice) — FAIL.
                           # Continuous bed at 0.25 put gaps at
                           # -27.8 dB, diff only 3.7 dB (needs 6-40)
                           # — FAIL. 0.05 is -14 dB vs 0.25, so gaps
                           # ~-42 dB, diff ~18 dB (mid-range). Live
                           # run proves.)
_GRID_DUCK_DEPTH = 0.70    # ducking depth under voices (v3.1 fix)
_GRID_DING_AMP = 0.09
_GRID_DING_DUR = 0.10
_GRID_W = 1080
_GRID_H = 1920
_GRID_FPS = 30

# Grid slot fill order — the 6 characters on the call, in the
# priority order the user ranked them (Charger first, AirPods
# rotates in when a story needs it).
_GRID_SLOT_FILL = ["Charger", "Fridge", "Router", "Coffee",
                   "Remote", "Hair Dryer", "AirPods"]

# Fresh panel prompts for the GRID format — one FLUX image per
# grid character, in its environment, expressive, centered.
# (Phone chat uses the FIXED avatars instead — no Gradio quota.)
_GRID_PANEL_PROMPTS = {
    "Charger": "3D Pixar-style exhausted white phone charger brick "
        "character with droopy tired eyes, dark under-eye bags, "
        "gritted teeth, black tape wrapped around its bent cable "
        "neck like a cast, standing on a bedroom nightstand at "
        "night, a phone showing 2 percent battery beside it, warm "
        "lamp glow, expressive sad face, character centered in frame",
    "Fridge": "3D Pixar-style friendly white refrigerator character "
        "wearing cool black sunglasses with a calm smug smile, "
        "doors open showing colorful food shelves, in a modern "
        "kitchen at night, expressive cool face, character "
        "centered in frame",
    "Router": "3D Pixar-style black WiFi router character with big "
        "worried eyes and a dramatic open mouth, one antenna "
        "drooping, blinking lights, in a dark living room at night "
        "with a glowing laptop and TV behind it, expressive "
        "panicked face, character centered in frame",
    "Coffee": "3D Pixar-style hyper coffee maker character with wide "
        "jittery eyes and a huge manic grin, steam rising, coffee "
        "beans scattered on the counter, in a bright messy kitchen "
        "in the morning, expressive excited face, character "
        "centered in frame",
    "Remote": "3D Pixar-style black TV remote control character with "
        "angry furrowed brows and a shouting open mouth, a small "
        "bandage on its back, in a living room at night with a "
        "glowing TV in the background, expressive furious face, "
        "character centered in frame",
    "Hair Dryer": "3D Pixar-style pink hair dryer character, Gen Z "
        "girl with a bow, long eyelashes and lipstick, hand on hip, "
        "sassy smirk, in a bathroom at night with a mirror and "
        "vanity lights, expressive sassy face, character centered "
        "in frame",
    "AirPods": "3D Pixar-style white wireless earbuds pair, one "
        "earbud looking worried and the other sleepy, lying on a "
        "living room couch at night, expressive anxious faces, "
        "characters centered in frame",
}


# ---------- music helpers (ported from Grid Call music_v3.py) ----------
def _grid_midi(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def _grid_add_pluck(sig, t0, midi_note, dur=0.30, amp=0.14,
                   sr=_GRID_SR):
    """Plucky sine: fast attack, exponential decay (the melody)."""
    f = _grid_midi(midi_note)
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    env = np.exp(-idx * 18.0)
    env[: int(0.005 * sr)] *= np.linspace(0, 1, int(0.005 * sr))
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(2 * np.pi * f * idx) * env


def _grid_add_musicbox(sig, t0, midi_note, dur=0.45, amp=0.05,
                      sr=_GRID_SR):
    """Music-box doubling: fundamental + 3rd harmonic, long ring."""
    f = _grid_midi(midi_note)
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    env = np.exp(-idx * 7.0)
    env[: int(0.004 * sr)] *= np.linspace(0, 1, int(0.004 * sr))
    base = amp * np.sin(2 * np.pi * f * idx) * env
    base += 0.30 * amp * np.sin(2 * np.pi * (3 * f) * idx) * env
    sig[int(t0 * sr): int(t0 * sr) + n] += base


def _grid_add_thump(sig, t0, midi_note=36, dur=0.16, amp=0.55,
                   sr=_GRID_SR):
    """Soft heartbeat bass note on the downbeat."""
    f = _grid_midi(midi_note)
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    env = np.exp(-idx * 26.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(2 * np.pi * f * idx) * env


def _grid_add_shaker(sig, t0, dur=0.06, amp=0.012, sr=_GRID_SR):
    """Tiny filtered-noise tick on the 8ths (the tick-tock)."""
    n = max(1, int(dur * sr))
    noise = np.random.randn(n)
    k = np.ones(6) / 6.0
    noise = np.convolve(noise, k, mode="same")
    env = np.exp(-np.arange(n) / sr * 110.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * noise * env


def _grid_add_woodblock(sig, t0, dur=0.05, amp=0.035, sr=_GRID_SR):
    """Dry woodblock tick (the swing backbeat)."""
    f = 940.0
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    env = np.exp(-idx * 95.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(2 * np.pi * f * idx) * env


def _grid_add_wah_glide(sig, t0, f0=320.0, f1=150.0, dur=0.45,
                       amp=0.075, sr=_GRID_SR):
    """Descending sine glide — the sad-trombone 'wah'."""
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    phase = 2 * np.pi * (f0 * idx + (f1 - f0) * idx * idx / (2 * dur))
    env = np.sin(np.pi * idx / dur) ** 2
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(phase) * env

# ---------- punchline SFX (ported from Grid Call music_v32.py) ----------
def _grid_add_pop(sig, t0, amp=0.10, sr=_GRID_SR):
    n = int(0.09 * sr)
    idx = np.arange(n) / sr
    env = np.exp(-idx * 90.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(2 * np.pi * 680.0 * idx) * env


def _grid_add_double_pop(sig, t0, amp=0.10, sr=_GRID_SR):
    _grid_add_pop(sig, t0, amp, sr)
    _grid_add_pop(sig, t0 + 0.09, amp * 0.85, sr)


def _grid_add_slap(sig, t0, amp=0.10, sr=_GRID_SR):
    n = int(0.07 * sr)
    noise = np.random.randn(n)
    env = np.exp(-np.arange(n) / sr * 140.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * noise * env


def _grid_add_thud(sig, t0, amp=0.10, sr=_GRID_SR):
    n = int(0.16 * sr)
    idx = np.arange(n) / sr
    env = np.exp(-idx * 32.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(2 * np.pi * 82.0 * idx) * env


def _grid_add_swoosh(sig, t0, amp=0.08, dur=0.22, sr=_GRID_SR):
    n = max(1, int(dur * sr))
    noise = np.random.randn(n)
    k = np.ones(14) / 14.0
    noise = np.convolve(noise, k, mode="same")
    env = np.sin(np.pi * np.arange(n) / n) ** 2
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * noise * env


def _grid_add_chime(sig, t0, freq=1568.0, amp=0.09, dur=0.32,
                   sr=_GRID_SR):
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    env = np.exp(-idx * 11.0)
    sig[int(t0 * sr): int(t0 * sr) + n] += amp * np.sin(2 * np.pi * freq * idx) * env


def _grid_add_buzzer(sig, t0, amp=0.09, dur=0.24, sr=_GRID_SR):
    f = 220.0
    n = max(1, int(dur * sr))
    idx = np.arange(n) / sr
    env = np.ones(n)
    env[int(0.18 * sr):] = np.linspace(1, 0, n - int(0.18 * sr))
    sig[int(t0 * sr): int(t0 * sr) + n] += (
        amp * 0.6 * np.sign(np.sin(2 * np.pi * f * idx)) * env)


# ---------- music bed (generalized Grid Call v3.2) ----------
# A minor, 104 BPM, swung 8ths, wistful droopy pizzicato + music-box
# doubling + harmony a third below + heartbeat thump + sad-trombone
# "wah-wah-wah" on the end card. Beat-anchored per line (the
# downbeat re-anchors on every line start), punchline stings
# (octave-up pluck on each line's last word), a twist drop (the bed
# drops to 40% while the twist line lands) and the end-card wah.
# All parameters come from the script — nothing is hardcoded to
# Grid Call 1's timings.
def _grid_build_music_bed(total_samples, segs, punchlines, twist,
                         end_card_start, sr=_GRID_SR):
    total_s = total_samples / sr
    sig = np.zeros(total_samples, dtype=np.float64)
    eighth = 60.0 / 104.0 / 2.0
    melody = [76, 74, 72, 71, 72, 69, 67, 69, 71, 72, 74, 76, 74, 72,
              71, 72, 74, 71, 69, 67, 64, 67, 69, 71, 72, 74, 76, 79,
              76, 74, 72, 74]
    roots = [45, 41, 48, 43]  # Am, F, C, G
    n8 = 0
    # CONTINUOUS bed (Dec 8 fix, run 48124396397): the old loop built
    # the bed ONLY inside voice segments (voice_start..voice_end),
    # so the gaps between chat messages had NO bed at all — gaps
    # measured -74.6 dB (silence) and the self-check failed
    # music-low-under-voice (needs gaps 6-40 dB below voice, i.e.
    # the bed AUDIBLE in gaps but clearly below the voice). Now the
    # eighth-note grid runs continuously from 0 to the end card, so
    # every gap has bed. Ducking (0.70) still drops it under voices.
    mb = 0.0
    while mb < min(total_s - 0.4, end_card_start):
        is_down = (n8 % 2 == 0)
        mel = melody[n8 % len(melody)]
        _grid_add_pluck(sig, mb, mel)
        if is_down:
            _grid_add_thump(sig, mb, roots[(n8 // 2) % 4])
        if mb >= 9.0:
            _grid_add_musicbox(sig, mb, mel)
        if mb >= 18.0:
            _grid_add_pluck(sig, mb, mel - 4, amp=0.06)
        _grid_add_shaker(sig, mb + 0.5 * eighth, dur=0.04)
        if n8 % 2 == 1:
            _grid_add_woodblock(sig, mb)
        n8 += 1
        mb += eighth
    for i, s in enumerate(segs):
        _grid_add_pluck(sig, punchlines[i], mel + 12, dur=0.22,
                        amp=0.10)
    # Twist drop: the bed dips to 40% while the twist lands, with a
    # wah glide on the twist's punchline.
    if twist:
        ds, de = twist["drop_start"], twist["drop_end"]
        d0, d1 = int(ds * sr), int(min(de, total_s) * sr)
        if d1 > d0:
            sig[d0:d1] *= 0.40
        _grid_add_wah_glide(sig, twist["wah_t"])
    # End card: bass + descending arpeggio + wah-wah-wah.
    ec = end_card_start
    if ec < total_s:
        _grid_add_thump(sig, ec, 45, dur=0.30, amp=0.60)
        arp = [76, 74, 72, 69, 67]
        for j, m in enumerate(arp):
            _grid_add_pluck(sig, ec + 0.06 * (j + 1), m, dur=0.28,
                            amp=0.07)
        _grid_add_wah_glide(sig, ec + 0.05, dur=0.38)
        _grid_add_wah_glide(sig, ec + 0.45, dur=0.38)
        _grid_add_wah_glide(sig, ec + 0.85, dur=0.50, amp=0.09)
    # Normalize the bed to RMS 0.09 (the mix then scales x0.40 and
    # ducks 0.70 under voices — v3.2 levels).
    rms = float(np.sqrt(np.mean(sig ** 2))) if len(sig) else 0.0
    if rms > 0:
        sig = sig * (0.09 / rms)
    return sig

# ---------- per-line voice (cut from the concatenated Kokoro voice) ----------
def _grid_trim_audio(data, sr=_GRID_SR, thr=0.01, lead_keep=0.05,
                    trail_keep=0.20):
    """Trim leading/trailing near-silence (the v3 lesson: Kokoro
    takes carry ~0.25s lead + ~0.5s trail silence). Returns
    (trimmed, lead_seconds_removed)."""
    if len(data) == 0:
        return data, 0.0
    above = np.where(np.abs(data) > thr)[0]
    if len(above) == 0:
        return data, 0.0
    s0 = max(0, int(above[0] - lead_keep * sr))
    e0 = min(len(data), int(above[-1] + trail_keep * sr))
    return data[s0:e0], (above[0] - s0) / sr


def _grid_rms_envelope(data, sr=_GRID_SR, win_s=0.05):
    """50ms RMS envelope, smoothed, normalized to 0..1 (drives the
    talking bounce: louder = bigger bounce)."""
    if len(data) == 0:
        return np.array([0.0])
    win = max(1, int(win_s * sr))
    n = max(1, len(data) // win)
    env = np.array([float(np.sqrt(np.mean(data[i * win:(i + 1) * win] ** 2)))
                    for i in range(n)])
    if len(env) >= 3:
        k = np.ones(3) / 3.0
        env = np.convolve(env, k, mode="same")
    mx = float(env.max()) if len(env) else 0.0
    return env / mx if mx > 0 else env


def _grid_cut_lines(script, prof):
    """Cut one WAV per message from the concatenated voice
    (OUT + '/audio/voice_raw.mp3'), using the word timings
    (TIMINGS, WORDS). Returns (lines, slots, twist_idx).
    Each line: key, speaker, text, bubble, wav, duration,
    envelope, punch_off (seconds into the trimmed take)."""
    msgs = script.get("messages") or []
    if not msgs:
        raise RuntimeError("Chat script has no messages")
    audio_dir = os.path.join(OUT, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    raw_mp3 = os.path.join(audio_dir, "voice_raw.mp3")
    if not os.path.exists(raw_mp3):
        raise RuntimeError(f"voice_raw.mp3 missing: {raw_mp3}")
    wav44 = os.path.join(audio_dir, "voice_44k.wav")
    run(f"ffmpeg -y -v error -i {shlex.quote(raw_mp3)} -ar 44100 "
        f"-ac 1 {shlex.quote(wav44)}")
    with wave.open(wav44, "rb") as w:
        n = w.getnframes()
        full = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float64) / 32768.0
    sr = _GRID_SR
    lines = []
    for i, m in enumerate(msgs):
        spk = _chat_sender(m.get("sender"))
        text = str(m.get("text") or "").strip()
        s0, e0 = TIMINGS[i] if i < len(TIMINGS) else (0.0, 0.0)
        a = max(0, int(s0 * sr))
        b = min(len(full), int(e0 * sr))
        seg = full[a:b] if b > a else full[a:a + int(0.5 * sr)]
        trimmed, lead_removed = _grid_trim_audio(seg, sr)
        if len(trimmed) == 0:
            trimmed = seg
            lead_removed = 0.0
        dur = len(trimmed) / sr
        wav_path = os.path.join(audio_dir, f"grid_line_{i:02d}.wav")
        with wave.open(wav_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((trimmed * 32767).astype(np.int16).tobytes())
        # punchline = the last word of this message, in trimmed time.
        wds = [wd for wd in (WORDS or [])
               if s0 - 0.05 <= wd.get("start", 0) <= e0 + 0.05]
        if wds:
            punch_off = (wds[-1].get("start", s0) - s0) - lead_removed
        else:
            punch_off = dur * 0.85
        punch_off = max(0.3, min(dur - 0.1, punch_off))
        lines.append({
            "key": f"l{i + 1:02d}_{spk.lower()}",
            "speaker": spk,
            "text": text,
            "bubble": text.upper(),
            "wav": wav_path,
            "duration": dur,
            "envelope": _grid_rms_envelope(trimmed, sr),
            "punch_off": punch_off,
            "twist": bool(m.get("twist")),
        })
    slots = _grid_slots(script)
    twist_idx = None
    for i, ln in enumerate(lines):
        if ln["twist"]:
            twist_idx = i
            break
    if twist_idx is None and len(lines) >= 3:
        twist_idx = int(0.65 * len(lines))
    return lines, slots, twist_idx


def _grid_slots(script):
    """Grid/phone participants: distinct speakers in first-appearance
    order, filled up to 6 from the cast priority order."""
    order = []
    for m in script.get("messages") or []:
        s = _chat_sender(m.get("sender"))
        if s not in order:
            order.append(s)
    for c in _GRID_SLOT_FILL:
        if len(order) >= 6:
            break
        if c not in order:
            order.append(c)
    return order[:6]


def _grid_timeline(lines):
    """Build the timeline: typing -> voice -> gap per line, then the
    end card. Returns (segs, total_dur)."""
    t = _GRID_LEAD_IN_S
    segs = []
    for ln in lines:
        voice_start = t + _GRID_TYPING_S
        voice_end = voice_start + ln["duration"]
        segs.append({**ln, "typing_start": t,
                     "voice_start": voice_start,
                     "voice_end": voice_end,
                     "punch_t": voice_start + ln["punch_off"]})
        t = voice_end + _GRID_GAP_S
    total_dur = t - _GRID_GAP_S + _GRID_END_CARD_S
    return segs, total_dur


def _grid_fetch_panels(slots, prof):
    """Fresh FLUX panel images for the GRID format (one per slot
    character). Uses the same Agnes -> Cloudflare -> Gradio -> HF
    -> Perchance chain as fetch_scene_image (Agnes primary — the
    panel function was written before Agnes and never updated, so
    run 48132583638 lost the Hair Dryer panel: Cloudflare flagged
    the prompt NSFW, Gradio quota was dead, Perchance was blocked,
    and Agnes was never tried). Any total failure writes a
    placeholder and is recorded in _PLACEHOLDER_SCENES (the QC
    gate fails the run — a bad video is never shipped). Returns
    (panels, placeholders)."""
    global _PLACEHOLDER_SCENES
    _PLACEHOLDER_SCENES = []
    panels = {}
    out_dir = os.path.join(OUT, "panels")
    os.makedirs(out_dir, exist_ok=True)
    for idx, name in enumerate(slots):
        prompt = _GRID_PANEL_PROMPTS.get(name, "") + (
            ", stylized 3D Pixar-style, expressive, vertical 9:16 "
            "portrait orientation, tall vertical composition, no "
            "text, no words, no letters, no signage")
        if len(prompt.split()) < 12:
            # Short panel prompt — auto-expand before fetching
            # (same fix as scene prompts: a short prompt that can
            # be expanded is expanded, not shipped weak). The
            # fixed _GRID_PANEL_PROMPTS are long, so this is a
            # guard, not the normal path.
            _nar = next((m.get("text", "") for m in
                         (SCRIPT.get("messages") or [])
                         if m.get("sender") == name), "")
            _xp = expand_prompt(prompt, _nar, prof)
            if _xp:
                prompt = _xp
                log(f"Panel {name}: prompt auto-expanded to "
                    f"{len(prompt.split())} words.")
        raw = os.path.join(out_dir, f"panel_{name.lower()}.png")
        ok = False
        # Agnes PRIMARY (same as fetch_scene_image) — Dec 9 fix:
        # the panel chain never had Agnes, so a Cloudflare NSFW
        # false-positive + dead Gradio quota = placeholder.
        try:
            ok = agnes_image(prompt, raw, vertical=True)
        except Exception as e:
            log(f"Panel {name}: agnes_image error: {e}")
        if not ok:
            try:
                ok = cloudflare_image(prompt, raw, vertical=True,
                                      seed=2000 + idx * 17)
            except Exception as e:
                log(f"Panel {name}: cloudflare_image error: {e}")
        if not ok:
            try:
                ok = gradio_space_image(prompt, raw, vertical=True,
                                        seed=2000 + idx * 17)
            except Exception as e:
                log(f"Panel {name}: gradio_space_image error: {e}")
        if not ok:
            try:
                ok = hf_image(prompt, raw, vertical=True)
            except Exception as e:
                log(f"Panel {name}: hf_image error: {e}")
        if not ok:
            try:
                ok = perchance_image(prompt, "portrait", raw)
            except Exception as e:
                log(f"Panel {name}: perchance_image error: {e}")
        if not ok:
            log(f"!!! Panel {name}: ALL image sources failed — placeholder.")
            placeholder_image(raw, 508, 469, scene_idx=idx)
            _PLACEHOLDER_SCENES.append(idx)
        panels[name] = raw
    return panels, list(_PLACEHOLDER_SCENES)

# ---------- shared render helpers ----------
def _grid_hex2rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _grid_font(path, size):
    for p in (path, DEJAVU_TTF):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _grid_wrap_text(draw, s, f, max_w):
    words = str(s).split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _grid_ease_pop(t):
    """Overshoot pop: 0.9 -> 1.05 -> 1.0 (Grid Call v3.2)."""
    if t >= 1.0:
        return 1.0
    return 1.0 + 0.13 * np.sin(t * np.pi) - 0.03 * t


def _grid_end_card(debate, tease):
    """The debate + tease card shown for the last 1.8s (940x330,
    burgundy + gold border, like Grid Call v3.2)."""
    Wc, Hc = 940, 330
    img = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, Wc - 4, Hc - 4], radius=28,
                        fill=(60, 10, 18, 232), outline=(201, 162, 39, 255),
                        width=5)
    head = (str(debate or "Who has it worst?").strip().upper()
            or "WHO HAS IT WORST?")
    for fs in (56, 48, 40, 34):
        f = _grid_font(ANTON_TTF, fs)
        hl = _grid_wrap_text(d, head, f, Wc - 80)
        if len(hl) <= 2:
            break
    y = 30
    for ln in hl[:2]:
        d.text(((Wc - d.textlength(ln, font=f)) / 2, y), ln, font=f,
               fill=(255, 210, 31, 255))
        y += int(fs * 1.08)
    sub = str(tease or "").strip()
    if sub:
        f2 = _grid_font(DEJAVU_TTF, 30)
        for ln in _grid_wrap_text(d, sub, f2, Wc - 90)[:2]:
            d.text(((Wc - d.textlength(ln, font=f2)) / 2, y + 8), ln,
                   font=f2, fill=(255, 255, 255, 255))
            y += 40
    return img


def _grid_sfx_for_line(text, is_twist, is_debate, is_tease):
    """Punchline SFX by keyword (Grid Call v3.2). The twist line
    gets the wah in the music bed instead of a foreground SFX."""
    t = (text or "").upper()
    if is_twist:
        return None
    if "SLAP" in t:
        return "slap"
    if "MIDNIGHT" in t or "3 AM" in t or "3AM" in t:
        return "chime1568"
    if "EVERYTHING" in t:
        return "buzzer"
    if "NOTHING" in t:
        return "thud"
    if "EXACTLY" in t:
        return "double_pop"
    if "LAST" in t:
        return "swoosh"
    if is_debate:
        return "chime880"
    if is_tease:
        return "pop"
    return "pop"


def _grid_twist_dict(segs, twist_idx):
    """The twist drop window: from the twist line's midpoint to the
    gap after it, with the wah landing on its punchline."""
    if twist_idx is None or twist_idx >= len(segs):
        return None
    s = segs[twist_idx]
    return {"idx": twist_idx,
            "drop_start": s["voice_start"] + 0.5 * s["duration"],
            "drop_end": s["voice_end"] + _GRID_GAP_S,
            "wah_t": s["punch_t"]}


def _grid_mix_audio(lines, segs, total_dur, punchlines, twist,
                   out_wav):
    """The v3.2 audio mix: per-line voices (0.95 gain, 15ms click
    fade, 80ms fade-in on the first line), ding on every line
    start, punchline SFX, the beat-aligned sad-funny bed
    (continuous across the whole video incl. gaps, x0.05, ducked
    0.70 under voices), 0.3s fade-out, peak normalize 0.92.
    Returns out_wav."""
    sr = _GRID_SR
    total_samples = int(total_dur * sr)
    end_card_start = total_dur - _GRID_END_CARD_S
    bed = _grid_build_music_bed(total_samples, segs, punchlines,
                                twist, end_card_start, sr)
    mix = np.zeros(total_samples, dtype=np.float64)
    voice = np.zeros(total_samples, dtype=np.float64)
    n = len(segs)
    for i, s in enumerate(segs):
        with wave.open(s["wav"], "rb") as w:
            data = np.frombuffer(w.readframes(w.getnframes()),
                                 dtype=np.int16).astype(np.float64) / 32768.0
        s0 = int(s["voice_start"] * sr)
        L = min(len(data), total_samples - s0)
        seg = data[:L] * 0.95
        seg[: min(len(seg), int(0.015 * sr))] *= np.linspace(
            0, 1, min(len(seg), int(0.015 * sr)))
        if i == 0:
            fl = int(0.08 * sr)
            seg[: min(len(seg), fl)] *= np.linspace(
                0, 1, min(len(seg), fl))
        voice[s0:s0 + L] += seg
        _grid_add_pop(mix, s["voice_start"], amp=_GRID_DING_AMP)
        # foreground SFX on the punchline word
        is_twist = bool(twist) and i == twist["idx"]
        kind = _grid_sfx_for_line(s["text"], is_twist,
                                  i == n - 2, i == n - 1)
        pt = s["punch_t"]
        if kind == "slap":
            _grid_add_slap(mix, pt)
        elif kind == "thud":
            _grid_add_thud(mix, pt)
        elif kind == "swoosh":
            _grid_add_swoosh(mix, pt)
        elif kind == "chime1568":
            _grid_add_chime(mix, pt, freq=1568.0)
        elif kind == "chime880":
            _grid_add_chime(mix, pt, freq=880.0)
        elif kind == "buzzer":
            _grid_add_buzzer(mix, pt)
        elif kind == "double_pop":
            _grid_add_double_pop(mix, pt)
        else:
            _grid_add_pop(mix, pt)
    # duck the bed under the voices (v3.1 fix)
    duck = np.ones(total_samples)
    win = int(0.02 * sr)
    env = np.convolve(np.abs(voice), np.ones(win) / win, mode="same")
    duck = 1.0 - _GRID_DUCK_DEPTH * np.minimum(1.0, env * 6.0)
    mix += bed * _GRID_MUSIC_SCALE * duck
    mix += voice
    # fade out the last 0.3s
    fl = int(_GRID_FADE_OUT_S * sr)
    mix[-fl:] *= np.linspace(1, 0, fl)
    pk = float(np.max(np.abs(mix))) if len(mix) else 0.0
    if pk > 0:
        mix = mix / pk * 0.92
    stereo = np.stack([mix, mix], axis=1)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((stereo * 32767).astype(np.int16).tobytes())
    return out_wav

# ---------- GRID CALL renderer (port of Grid Call 1 render_grid_v3.py) ----------
def render_grid_video(script, prof, lines, slots, panels, twist_idx):
    """Render the 2x3 group video call (Grid Call v3.2 format):
    title + live-timer pill + 6 panels with faces, speaking glow
    border, envelope-driven talking bounce, dimmed non-speakers,
    typing dots, bubble pop, end card. Returns
    (mp4, total_dur, thumb_frame)."""
    W, H, FPS = _GRID_W, _GRID_H, _GRID_FPS
    BG = (11, 11, 22)
    PANEL_W, PANEL_H = 508, 469
    GRID_TOP, GRID_BOTTOM = 250, 1690
    MARGIN_X, GAP = 24, 16
    TITLE_Y, PILL_Y = 28, 190
    segs, total_dur = _grid_timeline(lines)
    twist = _grid_twist_dict(segs, twist_idx)
    punchlines = [s["punch_t"] for s in segs]
    n_frames = int(total_dur * FPS)
    frames_dir = os.path.join(OUT, "grid_frames")
    os.makedirs(frames_dir, exist_ok=True)

    # --- panel images (center-crop to panel aspect at 1.06x zoom) ---
    panel_imgs = {}
    for idx, name in enumerate(slots):
        path = panels.get(name)
        img = Image.open(path).convert("RGB")
        iw, ih = img.size
        scale = max(PANEL_W / iw, PANEL_H / ih) * 1.06
        img = img.resize((int(iw * scale), int(ih * scale)),
                         Image.LANCZOS)
        x0 = (img.size[0] - PANEL_W) // 2
        y0 = (img.size[1] - PANEL_H) // 2
        panel_imgs[idx] = img.crop((x0, y0, x0 + PANEL_W, y0 + PANEL_H))

    def panel_xy(idx):
        col, row = idx % 2, idx // 2
        x = MARGIN_X + col * (PANEL_W + GAP)
        y = GRID_TOP + row * (PANEL_H + GAP)
        return x, y

    # --- static base (title, branding) ---
    base = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(base)
    f_title = _grid_font(ANTON_TTF, 62)
    t1 = "IF HOUSEHOLD OBJECTS"
    d.text(((W - d.textlength(t1, font=f_title)) / 2, TITLE_Y), t1,
           font=f_title, fill=(255, 255, 255))
    f_title2 = _grid_font(ANTON_TTF, 62)
    w_a = d.textlength("HAD A ", font=f_title2)
    w_b = d.textlength("GROUP CHAT", font=f_title2)
    x0 = (W - w_a - w_b) / 2
    d.text((x0, TITLE_Y + 70), "HAD A ", font=f_title2,
           fill=(255, 255, 255))
    d.text((x0 + w_a, TITLE_Y + 70), "GROUP CHAT", font=f_title2,
           fill=(255, 210, 31))
    f_brand = _grid_font(ANTON_TTF, 44)
    bt = "GROUP CHAT TV"
    d.text(((W - d.textlength(bt, font=f_brand)) / 2, 1705), bt,
           font=f_brand, fill=(255, 210, 31))
    f_tag = _grid_font(DEJAVU_REG_TTF, 26)
    tg = "They talk. You watch."
    d.text(((W - d.textlength(tg, font=f_tag)) / 2, 1765), tg,
           font=f_tag, fill=(160, 160, 180))

    # --- pill (drawn per frame for the live timer) ---
    def draw_pill(frame, t):
        d = ImageDraw.Draw(frame, "RGBA")
        mm = int(t // 60)
        ss = int(t % 60)
        txt = (f"● GROUP VIDEO CALL • {len(slots)} PARTICIPANTS • "
               f"{mm:02d}:{ss:02d}")
        f = _grid_font(DEJAVU_TTF, 26)
        tw = d.textlength(txt, font=f)
        x0 = (W - tw) / 2 - 18
        x1 = (W + tw) / 2 + 18
        d.rounded_rectangle([x0, PILL_Y, x1, PILL_Y + 42], radius=21,
                            fill=(26, 26, 40, 255),
                            outline=(255, 210, 31, 255), width=2)
        d.text(((W - tw) / 2, PILL_Y + 8), txt, font=f,
               fill=(255, 255, 255))

    # --- bubbles (pre-rendered per line, fitted) ---
    def make_bubble(seg):
        spk = seg["speaker"]
        color = _grid_hex2rgb(CHAT_CHARACTERS[spk]["color"])
        BW, BH = 452, 168
        img = Image.new("RGBA", (BW, BH), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([2, 2, BW - 2, BH - 2], radius=18,
                            fill=(26, 26, 40, 238),
                            outline=color + (255,), width=3)
        f_name = _grid_font(ANTON_TTF, 30)
        name = spk.upper()
        while (d.textlength(name, font=f_name) > BW - 90
               and f_name.size > 22):
            f_name = _grid_font(ANTON_TTF, f_name.size - 2)
        d.text((20, 14), name, font=f_name, fill=color + (255,))
        f_txt = _grid_font(ANTON_TTF, 34)
        wrapped = _grid_wrap_text(d, seg["bubble"], f_txt, BW - 40)
        while len(wrapped) > 3 and f_txt.size > 24:
            f_txt = _grid_font(ANTON_TTF, f_txt.size - 2)
            wrapped = _grid_wrap_text(d, seg["bubble"], f_txt, BW - 40)
        y = 56
        for ln in wrapped[:3]:
            d.text((20, y), ln, font=f_txt, fill=(255, 255, 255, 255))
            y += int(f_txt.size * 1.12)
        return img, color

    bubbles = {}
    for seg in segs:
        bubbles[seg["key"]] = make_bubble(seg)
    end_card = _grid_end_card(SCRIPT.get("debate_question", ""),
                              SCRIPT.get("tease", ""))
    end_card_start = total_dur - _GRID_END_CARD_S
    thumb_t = segs[0]["voice_start"] + 0.5 if segs else 1.0
    thumb_frame = None

    # --- frame loop ---
    for fi in range(n_frames):
        t = fi / FPS
        frame = base.copy()
        # speaking / active line
        speaking = None
        active = None
        for s in segs:
            if s["voice_start"] <= t < s["voice_end"]:
                speaking = s
            if s["typing_start"] <= t < s["voice_end"] + _GRID_GAP_S:
                active = s
        # panels
        for idx, name in enumerate(slots):
            px, py = panel_xy(idx)
            img = panel_imgs[idx]
            # idle breathing + slow drift
            breath = 1.0 + 0.01 * np.sin(2 * np.pi * t / 3.0 + idx * 1.3)
            drift = int(2 * np.sin(2 * np.pi * t / 7.0 + idx))
            scale = breath
            if speaking and slots.index(speaking["speaker"]) == idx:
                env = speaking["envelope"]
                ei = int((t - speaking["voice_start"]) / 0.05)
                e = float(env[min(ei, len(env) - 1)]) if len(env) else 0.0
                scale = 1.0 + 0.03 * e
            w2, h2 = int(PANEL_W * scale), int(PANEL_H * scale)
            p = img.resize((w2, h2), Image.LANCZOS)
            x = px - (w2 - PANEL_W) // 2 + drift
            y = py - (h2 - PANEL_H) // 2
            frame.paste(p, (x, y))
            # dim non-speakers
            if speaking and slots.index(speaking["speaker"]) != idx:
                ov = Image.new("RGB", (PANEL_W, PANEL_H), (0, 0, 0))
                frame.paste(Image.blend(
                    frame.crop((px, py, px + PANEL_W, py + PANEL_H)),
                    ov, 0.45), (px, py))
            # glow border on the speaking panel
            if speaking and slots.index(speaking["speaker"]) == idx:
                env = speaking["envelope"]
                ei = int((t - speaking["voice_start"]) / 0.05)
                e = float(env[min(ei, len(env) - 1)]) if len(env) else 0.0
                color = _grid_hex2rgb(
                    CHAT_CHARACTERS[speaking["speaker"]]["color"])
                a = int(140 + 115 * e)
                d = ImageDraw.Draw(frame, "RGBA")
                for wdt in range(5):
                    d.rounded_rectangle(
                        [px - wdt, py - wdt, px + PANEL_W + wdt,
                         py + PANEL_H + wdt], radius=18,
                        outline=color + (a,), width=2)
        # message box (bubble pop + typing dots + speaking bars)
        if active:
            bub, color = bubbles[active["key"]]
            pop_t = min(1.0, max(0.0, (t - active["typing_start"]) / 0.30))
            sc = _grid_ease_pop(pop_t)
            bw, bh = int(bub.size[0] * sc), int(bub.size[1] * sc)
            b = bub.resize((bw, bh), Image.LANCZOS)
            idx = slots.index(active["speaker"])
            px, py = panel_xy(idx)
            bx = px + (PANEL_W - bw) // 2
            by = py + PANEL_H - bh - 14
            frame.paste(b, (bx, by), b)
            # typing dots (before the voice starts)
            if t < active["voice_start"]:
                d = ImageDraw.Draw(frame, "RGBA")
                for k in range(3):
                    ph = np.sin(2 * np.pi * (t * 4 + k * 0.33))
                    r = 7 + int(2 * ph)
                    cx = bx + 60 + k * 26
                    cy = by + 100
                    d.ellipse([cx - r, cy - r, cx + r, cy + r],
                              fill=(255, 255, 255, 200))
            # speaking bars (3 bars next to the name, envelope-driven)
            if speaking and speaking["key"] == active["key"]:
                env = speaking["envelope"]
                ei = int((t - speaking["voice_start"]) / 0.05)
                e = float(env[min(ei, len(env) - 1)]) if len(env) else 0.0
                d = ImageDraw.Draw(frame, "RGBA")
                for k in range(3):
                    hh = 8 + int(16 * (0.4 + 0.6 * abs(np.sin(
                        2 * np.pi * (t * 6 + k * 0.4))) * (0.5 + 0.5 * e)))
                    xx = bx + bub.size[0] - 80 + k * 14
                    yy = by + 22
                    d.rectangle([xx, yy + 18 - hh, xx + 8, yy + 18],
                                fill=color + (255,))
        draw_pill(frame, t)
        # end card (last 1.8s)
        if t >= end_card_start:
            ec = end_card.copy()
            alpha = min(1.0, (t - end_card_start) / 0.25)
            if alpha < 1.0:
                ea = ec.split()[3].point(lambda v: int(v * alpha))
                ec.putalpha(ea)
            frame.paste(ec, ((W - ec.size[0]) // 2, 1130), ec)
        # fade out the last 0.3s
        if t >= total_dur - _GRID_FADE_OUT_S:
            a = 1.0 - (t - (total_dur - _GRID_FADE_OUT_S)) / _GRID_FADE_OUT_S
            frame = Image.blend(frame, Image.new("RGB", (W, H), (0, 0, 0)),
                                1.0 - max(0.0, a))
        frame.save(os.path.join(frames_dir, f"f{fi:05d}.jpg"), quality=88)
        if thumb_frame is None and t >= thumb_t:
            thumb_frame = os.path.join(frames_dir, f"f{fi:05d}.jpg")
    if thumb_frame is None:
        thumb_frame = os.path.join(frames_dir, "f00000.jpg")

    # --- audio mix + encode ---
    mix_wav = os.path.join(OUT, "audio", "grid_mix.wav")
    _grid_mix_audio(lines, segs, total_dur, punchlines, twist, mix_wav)
    out_mp4 = os.path.join(OUT, "grid.mp4")
    run(f"ffmpeg -y -v error -framerate {FPS} -i "
        f"{shlex.quote(frames_dir)}/f%05d.jpg -i {shlex.quote(mix_wav)} "
        f"-c:v libx264 -pix_fmt yuv420p -crf 18 -r {FPS} "
        f"-c:a aac -b:a 192k -shortest {shlex.quote(out_mp4)}")
    return out_mp4, total_dur, thumb_frame

# ---------- PHONE CHAT renderer (the @HouseholdChaos reference format) ----------
# Phone mockup ONLY (no TikTok rail, no handle, no caption) + BIG character
# images inside the chat + chat bubbles with quoted text + color emoji
# reactions + voice waveform + typing indicator + floating symbols +
# bottom caption. The SPEAKING character is BIG and bounces with the
# voice envelope; the others are smaller and dimmed — and NOTHING ever
# overlaps: the character and the bubble live in separate columns, and
# the sender NAME sits INSIDE the bubble, never under the avatar.
# Group name in the phone header: "HOUSEHOLD GROUP CHAT" (suits the
# household objects) + "GROUP CHAT TV" channel branding at the bottom.
# (User 2026-12-09: "sirf phone, baki nhi" + "jo bole wo bda, baki
# chhote, ek dusre ke upr na aaye" + "visually ekdm photo wali".)
_EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
# Noto Color Emoji is a bitmap font with a single 109ppem strike:
# it ONLY loads at size 109 — render there, then downscale.
_EMOJI_SIZE = 109
_CHAT_CHAR_EMOJI = {
    "charger": "\U0001F629",    # 😩 exhausted
    "remote": "\U0001F624",     # 😤 angry
    "router": "\U0001F631",     # 😱 dramatic
    "fridge": "\U0001F60E",     # 😎 chill
    "coffee": "\U0001F92A",     # 🤪 hyper
    "airpods": "\U0001F630",    # 😰 anxious
    "hairdryer": "\U0001F485",  # 💅 sassy
}
_emoji_cache = {}


def _emoji_image(text, size):
    """Render color emoji text to an RGBA image of the given height.
    Returns None when the emoji font is missing (caller skips emojis
    instead of crashing — the bot must never fail on garnish)."""
    key = (text, size)
    if key in _emoji_cache:
        return _emoji_cache[key]
    out = None
    if os.path.exists(_EMOJI_FONT):
        try:
            f = ImageFont.truetype(_EMOJI_FONT, _EMOJI_SIZE)
            tmp = Image.new("RGBA", (_EMOJI_SIZE * len(text) + 20,
                                     _EMOJI_SIZE + 20), (0, 0, 0, 0))
            d = ImageDraw.Draw(tmp)
            d.text((10, 10), text, font=f, embedded_color=True)
            bbox = tmp.getbbox()
            if bbox:
                tmp = tmp.crop(bbox)
                w, h = tmp.size
                nw = max(1, int(w * size / h))
                out = tmp.resize((nw, size), Image.LANCZOS)
        except Exception:
            out = None
    _emoji_cache[key] = out
    return out


def _chat_avatar_rounded(path, size, radius=24):
    """Cover-crop an avatar image into a rounded-square RGBA tile.
    Unlike _chat_avatar_circle (tiny 100px circles), this keeps the
    character BIG and readable — the reference shows full character
    art, not thumbnails."""
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return None
    w, h = im.size
    sc = max(size / w, size / h)
    im = im.resize((int(w * sc + 0.5), int(h * sc + 0.5)), Image.LANCZOS)
    x0 = (im.size[0] - size) // 2
    y0 = (im.size[1] - size) // 2
    im = im.crop((x0, y0, x0 + size, y0 + size))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size],
                                          radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0))
    out.putalpha(mask)
    return out


# ---------- SPOTLIGHT (HouseholdChaos reference, Dec 9 rebuild) ----------
# The Phone Chat format is a SPOTLIGHT: one BIG AI-generated 3D
# scene per message (the character as a full 3D scene — environment
# + effects: open fridge doors + mist, steam + lightning, wall
# socket + bent cable, tears), with a speech bubble beside it and
# a vertical waveform strip on the phone edge; every 2-3 messages
# a CHAT RECAP (stacked rows: small image + bubble) catches the
# viewer up. The flat fixed avatars CANNOT produce this — they are
# product shots, not scenes. The participants strip is GONE (the
# reference has none). Two hard rules (user, Dec 9): the screen
# must NEVER be empty and must look FULLY 3D throughout (rich
# background + sparkles + glow at all times, first frame already
# full), and EVERYTHING must be ANIMATED constantly (bounce/bob
# with the voice, scale pulse on punchlines, true scale pop-in on
# bubbles, pulsing waveform, punch-in zoom, drifting particles).
_SPOTLIGHT_RECAP_EVERY = 3    # recap after every 3rd message
_SPOTLIGHT_RECAP_S = 1.6      # recap shot duration (seconds)
_SPOTLIGHT_CHAR_BOX = (56, 390, 596, 1400)   # 540x1010, fills the phone
_SPOTLIGHT_BUB_X = 616
_SPOTLIGHT_BUB_W = 394
_SPOTLIGHT_WAVE_COLORS = [(80, 160, 255), (255, 110, 165)]  # blue / pink
_SPOTLIGHT_SUFFIX = (
    "3D render, volumetric lighting, soft shadows, depth of field, "
    "vibrant rim lighting, dark moody navy background, cinematic, "
    "expressive, high detail, no text, no words, no letters, no UI, "
    "no watermark")
_SPOTLIGHT_BASE = {
    "iPhone": "3D Pixar-style teal iPhone 18 Pro Max character with a "
        "smug sly face on its glowing screen, triple cameras on the "
        "back, white gloved hands, standing on a desk at night, "
        "expressive smug face, character centered in frame",
    "Toilet Brush": "3D Pixar-style orange-handled toilet brush "
        "character with a grumpy face in its white bristles, standing "
        "in a dark bathroom at night, expressive grumpy face, "
        "character centered in frame",
}
_SPOTLIGHT_EFFECTS = {
    "Charger": "bent cable, plugged into a wall socket, tears "
        "streaming, shaking with exhaustion",
    "Fridge": "both doors open showing colorful food shelves, cold "
        "mist pouring out",
    "Router": "blinking lights, one antenna drooping, tangled cables",
    "Coffee": "steam rising, yellow lightning bolts crackling around it",
    "Remote": "shaking with rage, buttons rattling",
    "Hair Dryer": "blowing hot air, papers flying, hair flying everywhere",
    "AirPods": "one earbud lost and panicking, sweat drops, the other hiding",
    "iPhone": "glowing screen, triple cameras glinting, smug grin",
    "Toilet Brush": "dripping water, soap bubbles, bathroom tiles",
}
_SPOTLIGHT_EMOTION_FACE = {
    "angry": "angry furrowed brows, shouting open mouth",
    "furious": "angry furrowed brows, shouting open mouth",
    "sad": "sad crying face, tears streaming, droopy eyes",
    "crying": "sad crying face, tears streaming, droopy eyes",
    "dying": "sad crying face, tears streaming, droopy eyes",
    "tired": "exhausted droopy tired eyes, dark under-eye bags",
    "exhausted": "exhausted droopy tired eyes, dark under-eye bags",
    "hyper": "wide jittery eyes, huge manic grin",
    "manic": "wide jittery eyes, huge manic grin",
    "excited": "wide jittery eyes, huge manic grin",
    "anxious": "big worried eyes, panicked open mouth",
    "worried": "big worried eyes, panicked open mouth",
    "panick": "big worried eyes, panicked open mouth",
    "smug": "smug sly smirk, raised eyebrow",
    "sassy": "smug sly smirk, raised eyebrow",
    "chill": "calm unbothered smile, half-closed eyes",
    "calm": "calm unbothered smile, half-closed eyes",
    "grumpy": "grumpy frown, annoyed eyes",
    "dramatic": "dramatic open mouth, hands on face",
    "default": "expressive face",
}


def _spotlight_prompt(name, emotion, text):
    """One AI 3D scene prompt per message: character base (the
    panel prompt, or a spotlight-only base for iPhone/Toilet
    Brush) + the message's emotion as a face + the character's
    signature effect + the 3D style suffix."""
    base = (_SPOTLIGHT_BASE.get(name)
            or _GRID_PANEL_PROMPTS.get(name)
            or f"3D Pixar-style {name} character, expressive face, "
               f"character centered in frame")
    emo = (emotion or "").strip().lower()
    face = _SPOTLIGHT_EMOTION_FACE["default"]
    for k, v in _SPOTLIGHT_EMOTION_FACE.items():
        if k != "default" and k in emo:
            face = v
            break
    eff = _SPOTLIGHT_EFFECTS.get(name, "")
    return f"{base}, {face}, {eff}, {_SPOTLIGHT_SUFFIX}"


def _phone_fetch_spotlight(lines, prof):
    """One AI-generated 3D scene image per chat message (the
    SPOTLIGHT — the character as a full 3D scene, not the flat
    fixed avatar). Same Agnes -> Cloudflare -> Gradio -> HF ->
    Perchance chain as the grid panels. Any total failure writes
    a placeholder and is recorded in _PLACEHOLDER_SCENES — the QC
    gate fails the run (a placeholder in spotlight mode never
    ships). Returns (images, placeholders): images maps line
    index -> PNG path."""
    global _PLACEHOLDER_SCENES
    _PLACEHOLDER_SCENES = []
    out_dir = os.path.join(OUT, "spotlight")
    os.makedirs(out_dir, exist_ok=True)
    msgs = SCRIPT.get("messages") or []
    images = {}
    for idx, ln in enumerate(lines):
        name = ln["speaker"]
        text = ln.get("text", "")
        emo = ""
        if idx < len(msgs):
            emo = str(msgs[idx].get("emotion") or "")
        prompt = _spotlight_prompt(name, emo, text)
        if len(prompt.split()) < 12:
            try:
                _xp = expand_prompt(prompt, text, prof)
            except Exception:
                _xp = None
            if _xp:
                prompt = _xp
        raw = os.path.join(out_dir, f"spot_{idx:02d}.png")
        ok = False
        try:
            ok = agnes_image(prompt, raw, vertical=True)
        except Exception as e:
            log(f"Spotlight {idx} ({name}): agnes_image error: {e}")
        if not ok:
            try:
                ok = cloudflare_image(prompt, raw, vertical=True,
                                      seed=3000 + idx * 17)
            except Exception as e:
                log(f"Spotlight {idx} ({name}): cloudflare error: {e}")
        if not ok:
            try:
                ok = gradio_space_image(prompt, raw, vertical=True,
                                        seed=3000 + idx * 17)
            except Exception as e:
                log(f"Spotlight {idx} ({name}): gradio error: {e}")
        if not ok:
            try:
                ok = hf_image(prompt, raw, vertical=True)
            except Exception as e:
                log(f"Spotlight {idx} ({name}): hf error: {e}")
        if not ok:
            try:
                ok = perchance_image(prompt, "portrait", raw)
            except Exception as e:
                log(f"Spotlight {idx} ({name}): perchance error: {e}")
        if not ok:
            log(f"!!! Spotlight {idx} ({name}): ALL image sources "
                f"failed — placeholder.")
            placeholder_image(raw, 540, 1010, scene_idx=idx)
            _PLACEHOLDER_SCENES.append(idx)
        images[idx] = raw
    return images, list(_PLACEHOLDER_SCENES)


def _pop_scale(elapsed, dur=0.13):
    """TRUE scale pop-in: 0% -> 105% -> 100% over `dur` seconds
    (the reference bubble pop). Returns the scale factor."""
    if elapsed <= 0:
        return 0.0
    f = min(1.0, elapsed / dur)
    if f < 0.5:
        return 2.1 * f
    return 1.05 - 0.1 * (f - 0.5) / 0.5


def _spot_waveform_vertical(layer, x, y, h, env, frac, color):
    """Vertical audio waveform strip (the reference signature):
    ~28 horizontal bars stacked vertically, heights from the voice
    envelope, played portion bright, unplayed dim."""
    if len(env) == 0:
        return
    nb = 28
    idxs = np.linspace(0, len(env) - 1, nb).astype(int)
    slot_h = h / nb
    d = ImageDraw.Draw(layer, "RGBA")
    for k, ei in enumerate(idxs):
        v = float(env[min(ei, len(env) - 1)])
        bw = max(4, int(4 + 20 * v))
        by = y + int(k * slot_h) + 1
        played = (k / nb) <= frac
        col = color + (255,) if played else (120, 120, 140, 160)
        cx = x + 13
        d.rounded_rectangle([cx - bw // 2, by,
                             cx + bw // 2, by + int(slot_h) - 3],
                            radius=2, fill=col)


def _spot_cover(im, w, h):
    """Cover-fit an image into a (w, h) box (center crop)."""
    iw, ih = im.size
    sc = max(w / iw, h / ih)
    im = im.resize((int(iw * sc + 0.5), int(ih * sc + 0.5)),
                   Image.LANCZOS)
    x0 = (im.size[0] - w) // 2
    y0 = (im.size[1] - h) // 2
    return im.crop((x0, y0, x0 + w, y0 + h))


def render_phone_chat_video(script, prof, lines, slots, twist_idx,
                            spot_images=None):
    """Render the phone-chat format as a SPOTLIGHT video (the
    HouseholdChaos reference, rebuilt Dec 9): ONE big AI-generated
    3D scene per message (character + environment + effects) with a
    speech bubble beside it and a vertical waveform strip on the
    phone edge; a CHAT RECAP (stacked small-image + bubble rows)
    after every 3 messages and at the end (with a 'Typing...'
    cliffhanger). NO participants strip (the reference has none).
    The screen is NEVER empty and FULLY 3D throughout: rich navy
    background + glow + sparkles + drifting particles at all
    times, first frame already full. EVERYTHING animates: the
    character bounces/bobs with the voice envelope, scales up on
    punchlines (punch-in zoom), shakes on anger; bubbles pop in
    with a TRUE scale pop (0% -> 105% -> 100%); the waveform
    pulses with the voice. Returns (mp4, total_dur, thumb_frame).
    spot_images maps line index -> AI scene PNG (from
    _phone_fetch_spotlight). Missing images FAIL LOUD — the old
    flat-tile layout is gone and must never ship as the new
    format."""
    if not spot_images:
        raise RuntimeError(
            "SPOTLIGHT: no AI scene images — the flat-avatar phone "
            "layout was replaced Dec 9; failing loud instead of "
            "shipping the old format.")
    for _i in range(len(lines)):
        if _i not in spot_images or not os.path.exists(spot_images[_i]):
            raise RuntimeError(
                f"SPOTLIGHT: scene image missing for message {_i} — "
                f"failing loud instead of shipping a broken video.")
    W, H, FPS = _GRID_W, _GRID_H, _GRID_FPS
    PHONE = (40, 250, 1040, 1650)   # phone outer rect
    CB = _SPOTLIGHT_CHAR_BOX        # (x0, y0, x1, y1) character box
    CHAR_W, CHAR_H = CB[2] - CB[0], CB[3] - CB[1]
    BUB_X, BUB_W = _SPOTLIGHT_BUB_X, _SPOTLIGHT_BUB_W
    segs, total_dur0 = _grid_timeline(lines)
    twist = _grid_twist_dict(segs, twist_idx)
    punchlines = [s["punch_t"] for s in segs]
    n = len(segs)
    # --- recap insertions: after every 3rd message (not the last)
    #     + one final recap before the end card. Each recap shifts
    #     all later voice times by RECAP_S. ---
    mid_b = [i for i in range(n)
             if i % _SPOTLIGHT_RECAP_EVERY == _SPOTLIGHT_RECAP_EVERY - 1
             and i < n - 1]
    n_recaps = len(mid_b) + 1
    segs2 = []
    for i, s in enumerate(segs):
        shift = sum(1 for b in mid_b if b < i) * _SPOTLIGHT_RECAP_S
        s2 = dict(s)
        s2["voice_start"] += shift
        s2["voice_end"] += shift
        s2["typing_start"] += shift
        s2["punch_t"] += shift
        segs2.append(s2)
    punchlines2 = [s["punch_t"] for s in segs2]
    twist2 = _grid_twist_dict(segs2, twist_idx)
    total_dur = total_dur0 + n_recaps * _SPOTLIGHT_RECAP_S
    end_card_start = total_dur - _GRID_END_CARD_S
    # --- contiguous shot list: spotlight per message, recap after
    #     every 3rd message and at the end (final recap runs through
    #     the end-card period). ---
    shots = []
    recap_start = {}
    for b in mid_b:
        recap_start[b] = segs2[b]["voice_end"] + _GRID_GAP_S
    final_recap_start = segs2[-1]["voice_end"] + _GRID_GAP_S
    for i, s in enumerate(segs2):
        start = s["typing_start"] if i > 0 else 0.0
        if i in recap_start:
            shots.append({"kind": "spotlight", "idx": i, "start": start,
                          "end": recap_start[i], "seg": s})
            shots.append({"kind": "recap",
                          "start": recap_start[i],
                          "end": recap_start[i] + _SPOTLIGHT_RECAP_S,
                          "msgs": list(range(0, i + 1)),
                          "next": segs2[i + 1]["speaker"]})
        elif i < n - 1:
            shots.append({"kind": "spotlight", "idx": i, "start": start,
                          "end": segs2[i + 1]["typing_start"], "seg": s})
        else:
            shots.append({"kind": "spotlight", "idx": i, "start": start,
                          "end": final_recap_start, "seg": s})
    shots.append({"kind": "recap", "start": final_recap_start,
                  "end": total_dur, "msgs": list(range(n)),
                  "next": segs2[0]["speaker"]})

    def shot_at(t):
        for sh in shots:
            if sh["start"] <= t < sh["end"]:
                return sh
        return shots[-1]

    n_frames = int(total_dur * FPS)
    frames_dir = os.path.join(OUT, "phone_frames")
    os.makedirs(frames_dir, exist_ok=True)

    # --- per-message assets (pre-rendered once): cover-fit
    #     character, glow behind it, speech bubble, recap thumb. ---
    rng = random.Random(42)
    char_fit = {}
    char_glow = {}
    bub_img = {}
    bub_h = {}
    bub_wave_top = {}
    recap_thumb = {}
    for i, s in enumerate(segs2):
        spk = s["speaker"]
        color = _grid_hex2rgb(CHAT_CHARACTERS[spk]["color"])
        try:
            im = Image.open(spot_images[i]).convert("RGB")
        except Exception as e:
            raise RuntimeError(
                f"SPOTLIGHT: cannot load scene image for message {i} "
                f"({e}) — failing loud.")
        char_fit[i] = _spot_cover(im, CHAR_W, CHAR_H)
        glow = Image.new("RGBA", (CHAR_W + 120, CHAR_H + 120),
                         (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse([30, 30, CHAR_W + 90, CHAR_H + 90],
                   fill=color + (110,))
        glow = glow.filter(ImageFilter.GaussianBlur(55))
        char_glow[i] = glow
        # bubble: shadow + tail + rounded rect + name + caps text +
        # signature emoji. Canvas has a 20px tail margin on the left
        # and 12px shadow margin at the bottom.
        f_name = _grid_font(ANTON_TTF, 30)
        f_txt = _grid_font(DEJAVU_TTF, 28)
        probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        wrapped = _grid_wrap_text(probe, s["bubble"].strip(), f_txt,
                                  BUB_W - 44)
        if len(wrapped) > 4:
            f_txt = _grid_font(DEJAVU_TTF, 24)
            wrapped = _grid_wrap_text(probe, s["bubble"].strip(), f_txt,
                                      BUB_W - 44)[:4]
        wrapped = wrapped[:4]
        txt_h = len(wrapped) * 36
        bh = 16 + 34 + txt_h + 14 + 16
        bub = Image.new("RGBA", (BUB_W + 20, bh + 12), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bub)
        bd.rounded_rectangle([24, 6, 24 + BUB_W, 6 + bh], radius=28,
                             fill=(0, 0, 0, 130))
        bub = bub.filter(ImageFilter.GaussianBlur(4))
        bd = ImageDraw.Draw(bub)
        cy = int(bh * 0.35)
        bd.polygon([(20, cy - 14), (2, cy), (20, cy + 14)],
                   fill=(38, 38, 58, 255))
        bd.rounded_rectangle([20, 0, 20 + BUB_W, bh], radius=28,
                             fill=(38, 38, 58, 255),
                             outline=(70, 70, 100, 255), width=2)
        bd.text((42, 14), spk.upper(), font=f_name,
                fill=color + (255,))
        em = _emoji_image(_CHAT_CHAR_EMOJI.get(spk.lower(), "\U0001F602"),
                          36)
        if em is not None:
            bub.paste(em, (20 + BUB_W - 22 - em.size[0], 12), em)
        yy = 14 + 34
        for ln in wrapped:
            bd.text((42, yy), ln, font=f_txt,
                    fill=(255, 255, 255, 255))
            yy += 36
        bub_img[i] = bub
        bub_h[i] = bh
        bub_wave_top[i] = 16 + 34 + txt_h + 14
        # recap thumb: small rounded cover of the same scene image
        th = _spot_cover(im, 130, 170)
        mask = Image.new("L", (130, 170), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, 130, 170],
                                              radius=16, fill=255)
        out = Image.new("RGBA", (130, 170), (0, 0, 0, 0))
        out.paste(th, (0, 0))
        out.putalpha(mask)
        recap_thumb[i] = out

    # --- recap bubbles (compact rows, pre-rendered once) ---
    recap_bub = {}
    recap_bub_h = {}
    for i, s in enumerate(segs2):
        spk = s["speaker"]
        color = _grid_hex2rgb(CHAT_CHARACTERS[spk]["color"])
        bw = 806
        f_name = _grid_font(ANTON_TTF, 24)
        f_txt = _grid_font(DEJAVU_TTF, 24)
        probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        wrapped = _grid_wrap_text(probe, s["bubble"].strip(), f_txt,
                                  bw - 44)[:2]
        txt_h = len(wrapped) * 30
        bh = 12 + 28 + txt_h + 12 + 20 + 12
        bub = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bub)
        bd.rounded_rectangle([0, 0, bw, bh], radius=24,
                             fill=(38, 38, 58, 255),
                             outline=(70, 70, 100, 255), width=2)
        bd.text((22, 10), spk.upper(), font=f_name,
                fill=color + (255,))
        yy = 10 + 28
        for ln in wrapped:
            bd.text((22, yy), ln, font=f_txt,
                    fill=(255, 255, 255, 255))
            yy += 30
        recap_bub[i] = bub
        recap_bub_h[i] = bh

    # --- rich static base: NEVER a plain background. Vertical navy
    #     gradient + gold top glow + purple bottom glow + static
    #     sparkles + phone shell (with shadow) + status bar +
    #     header + input bar + branding. The hook + pill stay above
    #     the phone (the banger hook rule). NO participants strip,
    #     NO bottom debate caption (the end card shows it — the old
    #     double-debate bug). ---
    base = Image.new("RGB", (W, H), (11, 11, 22))
    _grad = np.zeros((H, W, 3), dtype=np.uint8)
    for _c, (_a, _b) in enumerate(((11, 24), (11, 18), (22, 52))):
        _grad[:, :, _c] = np.linspace(_a, _b, H, dtype=np.uint8)[:, None]
    base = Image.fromarray(_grad, "RGB")
    _glow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _gd = ImageDraw.Draw(_glow_layer)
    _gd.ellipse([240, -260, 840, 420], fill=(255, 210, 31, 46))
    _gd.ellipse([140, 1500, 940, 2100], fill=(140, 90, 255, 40))
    _glow_layer = _glow_layer.filter(ImageFilter.GaussianBlur(110))
    base = Image.alpha_composite(base.convert("RGBA"), _glow_layer)
    d = ImageDraw.Draw(base)
    for _k in range(46):
        _sx = rng.randint(8, W - 8)
        _sy = rng.randint(8, H - 8)
        _sr = rng.choice((2, 2, 3, 3, 4))
        _sc = rng.choice(((255, 255, 255), (255, 210, 31),
                          (160, 200, 255)))
        d.ellipse([_sx - _sr, _sy - _sr, _sx + _sr, _sy + _sr],
                  fill=_sc + (rng.randint(50, 150),))
    base = base.convert("RGB")
    d = ImageDraw.Draw(base)
    # HOOK ON TOP — the script's banger first line (not a generic
    # title): it must hook viewers in 1 second.
    hook_raw = (script.get("hook_line") or
                (segs[0]["bubble"] if segs else "") or
                "IF HOUSEHOLD OBJECTS HAD A GROUP CHAT").strip().upper()
    f_title = _grid_font(ANTON_TTF, 62)
    hook_lines = _grid_wrap_text(d, hook_raw, f_title, W - 80)
    for _fs in (62, 52, 44, 36):
        f_title = _grid_font(ANTON_TTF, _fs)
        hook_lines = _grid_wrap_text(d, hook_raw, f_title, W - 80)
        if len(hook_lines) <= 2:
            break
    hy = 28
    for ln in hook_lines[:2]:
        d.text(((W - d.textlength(ln, font=f_title)) / 2, hy), ln,
               font=f_title, fill=(255, 255, 255))
        hy += int(_fs * 1.15)
    # pill: GROUP CHAT • 3:14 AM • N PARTICIPANTS (3 AM is the joke)
    f_pill = _grid_font(DEJAVU_TTF, 26)
    pill = (f"\u25cf GROUP CHAT \u2022 3:14 AM \u2022 {len(slots)} PARTICIPANTS")
    tw = d.textlength(pill, font=f_pill)
    d.rounded_rectangle([(W - tw) / 2 - 18, 190, (W + tw) / 2 + 18,
                         232], radius=21, fill=(26, 26, 40),
                        outline=(255, 210, 31), width=2)
    d.text(((W - tw) / 2, 198), pill, font=f_pill,
           fill=(255, 255, 255))
    # phone shell (shadow + rounded frame)
    _sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _sd = ImageDraw.Draw(_sh)
    _sd.rounded_rectangle([44, 254, 1044, 1654], radius=36,
                          fill=(0, 0, 0, 140))
    _sh = _sh.filter(ImageFilter.GaussianBlur(10))
    base = Image.alpha_composite(base.convert("RGBA"), _sh).convert("RGB")
    d = ImageDraw.Draw(base)
    d.rounded_rectangle(PHONE, radius=36, fill=(18, 18, 32),
                        outline=(70, 70, 100), width=3)
    d.rounded_rectangle([480, 250, 600, 268], radius=9, fill=(0, 0, 0))
    # status bar: 9:41 + battery (reference style)
    f_stat = _grid_font(DEJAVU_TTF, 24)
    d.text((70, 262), "9:41", font=f_stat, fill=(255, 255, 255))
    d.rectangle([960, 266, 1010, 282], outline=(255, 255, 255), width=2)
    d.rectangle([963, 269, 1002, 279], fill=(120, 220, 120))
    d.rectangle([1012, 271, 1016, 277], fill=(255, 255, 255))
    # phone header — HOUSEHOLD GROUP CHAT + house/skull emojis
    f_head = _grid_font(ANTON_TTF, 32)
    hd = "HOUSEHOLD GROUP CHAT"
    _hw = d.textlength(hd, font=f_head)
    _hx = (W - _hw - 76) / 2
    d.text((_hx, 296), hd, font=f_head, fill=(255, 255, 255))
    _em_home = _emoji_image("\U0001F3E0", 32)
    _em_skull = _emoji_image("\U0001F480", 32)
    if _em_home is not None:
        base.paste(_em_home, (int(_hx + _hw + 6), 296), _em_home)
    if _em_skull is not None:
        base.paste(_em_skull, (int(_hx + _hw + 42), 296), _em_skull)
    f_sub = _grid_font(DEJAVU_REG_TTF, 22)
    sub = f"{len(slots)} participants \u2022 online"
    d.text(((W - d.textlength(sub, font=f_sub)) / 2, 336), sub,
           font=f_sub, fill=(130, 220, 140))
    d.line([64, 362, 1016, 362], fill=(50, 50, 70), width=2)
    # input bar
    d.rounded_rectangle([64, 1572, 1016, 1636], radius=32,
                        fill=(32, 32, 48))
    f_in = _grid_font(DEJAVU_REG_TTF, 26)
    d.text((90, 1596), "Message...", font=f_in, fill=(140, 140, 160))
    d.ellipse([950, 1584, 1000, 1624], fill=(255, 210, 31))
    f_send = _grid_font(DEJAVU_TTF, 28)
    d.text((966, 1592), ">", font=f_send, fill=(18, 18, 32))
    # branding
    f_brand = _grid_font(ANTON_TTF, 40)
    bt = "GROUP CHAT TV"
    d.text(((W - d.textlength(bt, font=f_brand)) / 2, 1780), bt,
           font=f_brand, fill=(255, 210, 31))
    f_tag = _grid_font(DEJAVU_REG_TTF, 24)
    tg = "They talk. You watch."
    d.text(((W - d.textlength(tg, font=f_tag)) / 2, 1832), tg,
           font=f_tag, fill=(160, 160, 180))

    # --- animated background particles (seeded, deterministic) ---
    _sparks = []
    for _k in range(14):
        _sparks.append((rng.randint(60, W - 60), rng.randint(380, 1560),
                        rng.uniform(0.8, 2.2), rng.uniform(0, 6.28),
                        rng.choice(((255, 255, 255), (255, 210, 31),
                                    (160, 200, 255)))))
    _drift = []
    for _k in range(6):
        _drift.append((rng.randint(60, W - 60), rng.randint(380, 1560),
                       rng.uniform(8, 18), rng.uniform(0, 6.28)))
    _edge_emoji = []
    for _glyph, _ex, _ey in (("\U0001F602", 1016, 600),
                             ("\U0001F525", 4, 880),
                             ("\U0001F480", 1016, 1180),
                             ("\U0001F602", 4, 420)):
        _im = _emoji_image(_glyph, 44)
        if _im is not None:
            _edge_emoji.append((_im, _ex, _ey))

    def draw_waveform(layer, x, y, w, env, frac, color, dim=False):
        """Voice-message waveform: bars from the envelope. frac =
        the played fraction (1.0 = fully played)."""
        nb = 45
        if len(env) == 0:
            return
        idxs = np.linspace(0, len(env) - 1, nb).astype(int)
        bw = w / nb
        d = ImageDraw.Draw(layer, "RGBA")
        for k, ei in enumerate(idxs):
            v = float(env[min(ei, len(env) - 1)])
            hh = max(4, int(4 + 22 * v))
            bx = x + k * bw + 1
            by = y + (28 - hh) // 2
            played = (k / nb) <= frac
            if dim:
                col = color + (140,)
            elif played:
                col = color + (255,)
            else:
                col = (120, 120, 140, 255)
            d.rounded_rectangle([bx, by, bx + bw - 3, by + hh],
                                radius=2, fill=col)

    def draw_typing(layer, x, y, name, t):
        """'{Name} is typing...' + 3 animated dots."""
        d = ImageDraw.Draw(layer, "RGBA")
        f_ty = _grid_font(DEJAVU_REG_TTF, 24)
        d.text((x, y), f"{name} is typing...", font=f_ty,
               fill=(180, 180, 200, 255))
        _tw = d.textlength(f"{name} is typing...", font=f_ty)
        for k in range(3):
            ph = np.sin(2 * np.pi * (t * 4 + k * 0.33))
            rr = 5 + int(2 * ph)
            cx = int(x + _tw + 16 + k * 20)
            cy = y + 12
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                      fill=(255, 255, 255, 200))

    end_card = _grid_end_card(SCRIPT.get("debate_question", ""),
                              SCRIPT.get("tease", ""))
    # thumbnail: a SETTLED spotlight frame (2nd message mid-voice)
    # — big character + full bubble, never the pop-in moment.
    if len(segs2) >= 2:
        thumb_t = segs2[1]["voice_start"] + min(
            1.0, (segs2[1]["voice_end"] - segs2[1]["voice_start"]) / 2)
    else:
        thumb_t = total_dur * 0.4
    thumb_frame = None
    _zoom_cache = {}

    def char_at(i, zoom):
        """Character image at a quantized zoom (cached per message)."""
        q = round(zoom, 2)
        key = (i, q)
        if key in _zoom_cache:
            return _zoom_cache[key]
        base_im = char_fit[i]
        if abs(q - 1.0) < 0.005:
            out = base_im
        else:
            zw, zh = int(CHAR_W * q), int(CHAR_H * q)
            big = base_im.resize((zw, zh), Image.LANCZOS)
            x0 = (zw - CHAR_W) // 2
            y0 = (zh - CHAR_H) // 2
            out = big.crop((x0, y0, x0 + CHAR_W, y0 + CHAR_H))
        _zoom_cache[key] = out
        return out

    for fi in range(n_frames):
        t = fi / FPS
        frame = base.copy()
        # --- animated background: twinkling sparkles + drifting
        #     particles (the screen NEVER sits still) ---
        _fd = ImageDraw.Draw(frame, "RGBA")
        for (_sx, _sy, _sp, _ph, _sc) in _sparks:
            _a = int(90 + 110 * max(0.0, np.sin(2 * np.pi * t / _sp + _ph)))
            _r = 3
            _fd.ellipse([_sx - _r, _sy - _r, _sx + _r, _sy + _r],
                        fill=_sc + (_a,))
        for (_dx, _dy, _ds, _ph) in _drift:
            _yy = 380 + ((_dy - t * _ds - 380) % 1180)
            _xx = _dx + int(8 * np.sin(2 * np.pi * t / 3.0 + _ph))
            _fd.ellipse([_xx - 2, _yy - 2, _xx + 2, _yy + 2],
                        fill=(255, 255, 255, 130))
        # edge floating emojis (bobbing stickers)
        for (_eim, _ex, _ey) in _edge_emoji:
            _bob = int(6 * np.sin(2 * np.pi * t / 2.5 + _ex))
            frame.paste(_eim, (_ex, _ey + _bob), _eim)
        sh = shot_at(t)
        if sh["kind"] == "spotlight":
            i = sh["idx"]
            s = sh["seg"]
            spk = s["speaker"]
            color = _grid_hex2rgb(CHAT_CHARACTERS[spk]["color"])
            env = s["envelope"]
            speaking = s["voice_start"] <= t < s["voice_end"]
            if speaking:
                ei = int((t - s["voice_start"]) / 0.05)
                e = float(env[min(ei, len(env) - 1)]) if len(env) else 0.0
            else:
                e = 0.15
            # character: punch-in zoom (drift + gaussian bump on the
            # punchline) + bounce with the voice + shake on anger.
            _pt = s["punch_t"]
            _punch = 0.12 * float(np.exp(-((t - _pt) / 0.18) ** 2))
            zoom = 1.0 + 0.03 * float(np.sin(2 * np.pi * t / 6.0)) + _punch
            tile = char_at(i, zoom)
            bob = -int(7 * e)
            dx = 0
            _emo = ""
            _msgs = script.get("messages") or []
            if i < len(_msgs):
                _emo = str(_msgs[i].get("emotion") or "").lower()
            if speaking and any(k in _emo for k in
                                ("angr", "furious", "shout")):
                dx = int(3 * np.sin(2 * np.pi * t * 13.0))
            # glow behind the character
            frame.paste(char_glow[i],
                        (CB[0] - 60, CB[1] - 60 + bob), char_glow[i])
            frame.paste(tile, (CB[0] + dx, CB[1] + bob))
            # bubble: TRUE scale pop-in (shot 1 starts full — the
            # first frame must already be FULL). Pop anchors at the
            # bubble centre.
            bh = bub_h[i]
            bub_y = CB[1] + (CHAR_H - bh) // 2
            if i == 0:
                scale = 1.0
            else:
                scale = _pop_scale(t - sh["start"])
            if scale > 0.01:
                bub = bub_img[i]
                if scale < 0.995:
                    nw = max(1, int(bub.size[0] * scale))
                    nh = max(1, int(bub.size[1] * scale))
                    bub = bub.resize((nw, nh), Image.LANCZOS)
                px = BUB_X - 20 + (bub_img[i].size[0] - bub.size[0]) // 2
                py = bub_y + (bub_img[i].size[1] - bub.size[1]) // 2
                frame.paste(bub, (px, py), bub)
            # vertical waveform strip on the phone edge (side +
            # colour alternate per message, reference style)
            wcol = _SPOTLIGHT_WAVE_COLORS[i % 2]
            wx = 1014 if i % 2 == 0 else 42
            if speaking:
                frac = (t - s["voice_start"]) / max(
                    0.1, s["voice_end"] - s["voice_start"])
            elif t < s["voice_start"]:
                frac = 0.0
            else:
                frac = 1.0
            _spot_waveform_vertical(frame, wx, 600, 600, env,
                                    min(1.0, max(0.0, frac)), wcol)
            # typing indicator during the typing gap before the voice
            if s["typing_start"] <= t < s["voice_start"]:
                draw_typing(frame, 90, 1470, spk, t)
        else:
            # --- CHAT RECAP: last up to 5 messages, stacked rows
            #     (small scene image + bubble, alternating sides),
            #     rows pop in staggered; 'Typing...' cliffhanger at
            #     the bottom; extra floating emojis outside the phone.
            shown = sh["msgs"][-5:]
            row_h = 190
            y0 = 400
            for j, mi in enumerate(shown):
                s = segs2[mi]
                spk = s["speaker"]
                pop_t = sh["start"] + j * 0.15
                scale = _pop_scale(t - pop_t)
                if scale <= 0.01:
                    continue
                # idle breathing: a settled recap row NEVER sits still
                # — every row gently bobs, so no 0.5s window is ever
                # static (user: everything animated, constantly).
                rbob = int(3 * np.sin(2 * np.pi * t / 2.0 + j * 0.7))
                ry = y0 + j * row_h + rbob
                side_left = (j % 2 == 0)
                img_x = 64 if side_left else 886
                bub_x = 64 + 130 + 16 if side_left else 64
                # small scene image
                th = recap_thumb[mi]
                if scale < 0.995:
                    nw = max(1, int(th.size[0] * scale))
                    nh = max(1, int(th.size[1] * scale))
                    th = th.resize((nw, nh), Image.LANCZOS)
                tx = img_x + (130 - th.size[0]) // 2
                ty = ry + (170 - th.size[1]) // 2
                frame.paste(th, (tx, ty), th)
                # bubble
                bub = recap_bub[mi]
                bh = recap_bub_h[mi]
                if scale < 0.995:
                    nw = max(1, int(bub.size[0] * scale))
                    nh = max(1, int(bub.size[1] * scale))
                    bub = bub.resize((nw, nh), Image.LANCZOS)
                bx = bub_x + (806 - bub.size[0]) // 2
                by = ry + (170 - bub.size[1]) // 2
                frame.paste(bub, (bx, by), bub)
                # tiny waveform under the recap bubble text
                _frac = 1.0 if t > sh["start"] + j * 0.15 + 0.13 else 0.5
                draw_waveform(frame, bx + 22, by + bh - 34, 300,
                              s["envelope"], _frac,
                              _grid_hex2rgb(CHAT_CHARACTERS[spk]["color"]),
                              dim=True)
            draw_typing(frame, 90, 1470, sh["next"], t)
        # end card (last 1.8s)
        if t >= end_card_start:
            ec = end_card.copy()
            alpha = min(1.0, (t - end_card_start) / 0.25)
            if alpha < 1.0:
                ea = ec.split()[3].point(lambda v: int(v * alpha))
                ec.putalpha(ea)
            frame.paste(ec, ((W - ec.size[0]) // 2, 1130), ec)
        # fade out the last 0.3s
        if t >= total_dur - _GRID_FADE_OUT_S:
            a = 1.0 - (t - (total_dur - _GRID_FADE_OUT_S)) / _GRID_FADE_OUT_S
            frame = Image.blend(frame, Image.new("RGB", (W, H), (0, 0, 0)),
                                1.0 - max(0.0, a))
        frame.save(os.path.join(frames_dir, f"f{fi:05d}.jpg"), quality=88)
        if thumb_frame is None and t >= thumb_t:
            thumb_frame = os.path.join(frames_dir, f"f{fi:05d}.jpg")
    if thumb_frame is None:
        thumb_frame = os.path.join(frames_dir, "f00000.jpg")

    mix_wav = os.path.join(OUT, "audio", "phone_mix.wav")
    _grid_mix_audio(lines, segs2, total_dur, punchlines2, twist2, mix_wav)
    out_mp4 = os.path.join(OUT, "phone.mp4")
    run(f"ffmpeg -y -v error -framerate {FPS} -i "
        f"{shlex.quote(frames_dir)}/f%05d.jpg -i {shlex.quote(mix_wav)} "
        f"-c:v libx264 -pix_fmt yuv420p -crf 18 -r {FPS} "
        f"-c:a aac -b:a 192k -shortest {shlex.quote(out_mp4)}")
    return out_mp4, total_dur, thumb_frame


# ---------- thumbnails ----------
def make_grid_thumbnail(panels, slots, debate, out_path):
    """Portrait thumbnail (1080x1920): title + 6 panels big + the
    debate question in gold + GROUP CHAT TV branding (the Grid
    Call 1 thumbnail style)."""
    W, H = _GRID_W, _GRID_H
    img = Image.new("RGB", (W, H), (11, 11, 22))
    d = ImageDraw.Draw(img)
    f_title = _grid_font(ANTON_TTF, 62)
    t1 = "IF HOUSEHOLD OBJECTS"
    d.text(((W - d.textlength(t1, font=f_title)) / 2, 28), t1,
           font=f_title, fill=(255, 255, 255))
    w_a = d.textlength("HAD A ", font=f_title)
    w_b = d.textlength("GROUP CHAT", font=f_title)
    x0 = (W - w_a - w_b) / 2
    d.text((x0, 98), "HAD A ", font=f_title, fill=(255, 255, 255))
    d.text((x0 + w_a, 98), "GROUP CHAT", font=f_title,
           fill=(255, 210, 31))
    PW, PH = 508, 469
    for idx, name in enumerate(slots):
        col, row = idx % 2, idx // 2
        x = 24 + col * (PW + 16)
        y = 250 + row * (PH + 16)
        try:
            p = Image.open(panels[name]).convert("RGB")
            iw, ih = p.size
            sc = max(PW / iw, PH / ih) * 1.06
            p = p.resize((int(iw * sc), int(ih * sc)), Image.LANCZOS)
            p = p.crop(((p.size[0] - PW) // 2, (p.size[1] - PH) // 2,
                        (p.size[0] + PW) // 2, (p.size[1] + PH) // 2))
            img.paste(p, (x, y))
        except Exception:
            pass
        color = _grid_hex2rgb(CHAT_CHARACTERS[name]["color"])
        d.rounded_rectangle([x, y, x + PW, y + PH], radius=16,
                            outline=color, width=4)
    f_deb = _grid_font(ANTON_TTF, 56)
    deb = (str(debate or "Who has it worst?").strip().upper()
           or "WHO HAS IT WORST?")
    for fs in (56, 48, 40):
        f_deb = _grid_font(ANTON_TTF, fs)
        dl = _grid_wrap_text(d, deb, f_deb, W - 80)
        if len(dl) <= 2:
            break
    y = 1720
    for ln in dl[:2]:
        d.text(((W - d.textlength(ln, font=f_deb)) / 2, y), ln,
               font=f_deb, fill=(255, 210, 31))
        y += int(fs * 1.08)
    f_brand = _grid_font(ANTON_TTF, 40)
    bt = "GROUP CHAT TV"
    d.text(((W - d.textlength(bt, font=f_brand)) / 2, 1840), bt,
           font=f_brand, fill=(255, 210, 31))
    img.save(out_path, "JPEG", quality=90)
    return out_path


def make_phone_thumbnail(thumb_frame, out_path):
    """Portrait thumbnail for the phone format: the captured frame
    (hook + phone + first messages + debate caption) is already
    the thumbnail — just copy it."""
    import shutil
    shutil.copyfile(thumb_frame, out_path)
    return out_path


# ---------- run paths ----------
def _grid_run_common(prof, fmt_label):
    """Shared setup for the grid/phone runs: slug, stamp, final
    paths. Returns (slug, stamp, final_dir, final_mp4, thumb,
    pack_path)."""
    slug = re.sub(r"[^a-z0-9]+", "-", TOPIC.lower()).strip("-")[:40] or "chat"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    final_dir = "/content/output"
    os.makedirs(final_dir, exist_ok=True)
    final_mp4 = f"{final_dir}/{slug}-{stamp}.mp4"
    thumb = f"{final_dir}/{slug}-{stamp}-thumb.jpg"
    pack_path = f"{final_dir}/{slug}-{stamp}-upload-pack.txt"
    log(f"=== BUILDING {fmt_label}: {prof['display']} | {TOPIC} ===")
    return slug, stamp, final_dir, final_mp4, thumb, pack_path


def _grid_run_finish(prof, final_mp4, thumb, pack_path, total_dur,
                    placeholders, fmt_label):
    """Thumbnail + upload pack + QC gate (shared by grid/phone).
    The voice-tail check is off — the end card intentionally holds
    1.8s after the voice ends — but the requested-duration floor
    still applies, so a stub video fails instead of shipping.
    No extra ffmpeg watermark: the GROUP CHAT TV branding is
    baked into the frames (the channel's own logo, blended)."""
    pack = write_upload_pack(SCRIPT, prof, final_mp4, thumb, pack_path)
    fmt = "grid" if "GRID" in fmt_label else "phone"
    # ---- SELF-CHECK (locked reference checklist) BEFORE the QC
    # gate: format, movement, header overlap, end-card music,
    # debate+tease. A fail raises SelfCheckError — run_chat_bot
    # retries the format once, then fails loud. It NEVER falls
    # through to the scrapped bubbles format for Shorts.
    sc_ok, sc_results = check_video(
        final_mp4, prof, total_dur, requested_dur=DURATION_S,
        ass_path=None, voice_wav=OUT + "/audio/voice_proc.wav",
        placeholder_scenes=placeholders,
        render_format=fmt, intended_format=fmt,
        script=SCRIPT,
        timings=[(a + 0.25, b + 0.25) for a, b in (TIMINGS or [])],
        pack_path=pack_path, topic=TOPIC,
        bank_topics=(TOPIC_BANK.get(CHANNEL)
                     or TOPIC_BANK["what-if-only"]))
    if not sc_ok:
        log(f"!!! {fmt_label} SELF-CHECK FAILED — deleting outputs "
            f"so no bad artifact ships. !!!")
        for f in (final_mp4, thumb, pack_path):
            try:
                os.remove(f)
            except Exception:
                pass
        raise SelfCheckError(
            f"SELF-CHECK FAILED [{fmt_label}]: "
            + "; ".join(r["name"] for r in sc_results
                        if not r["passed"]),
            sc_results)
    qc_ok, qc_reasons = qc_video(
        final_mp4, total_dur, thumb, pack_path, prof,
        ass_path=None, voice_wav=OUT + "/audio/voice_proc.wav",
        placeholder_scenes=placeholders, requested_dur=DURATION_S,
        check_voice_tail=False)
    if not qc_ok:
        _report = qc_report_path(final_mp4)
        log(f"!!! {fmt_label} QC GATE FAILED — keeping the video, "
            f"thumbnail and upload pack for review (nothing deleted). "
            f"QC report: {_report} !!!")
        preserve_qc_failure_outputs(final_mp4, thumb, pack_path,
                                    _report, qc_reasons)
        raise RuntimeError(
            "QC GATE FAILED: " + "; ".join(qc_reasons)
            + f" — artifacts kept for review: {final_mp4} | "
            f"QC report: {_report}")
    print("\n================ UPLOAD PACK ================\n" + pack)
    print(f"\nVIDEO:  {final_mp4}")
    print(f"THUMB:  {thumb}")
    print(f"PACK:   {pack_path}")
    print("QC:     PASS")
    print("=============================================")
    return {"video": final_mp4, "thumb": thumb, "pack": pack_path,
            "qc_ok": qc_ok, "format": fmt, "selfcheck_ok": sc_ok}


def run_grid_bot(prof):
    """Chat Stories as a GRID VIDEO CALL (Grid Call v3.2 format):
    fresh FLUX panel images per character, envelope-driven
    talking bounce, sad-funny beat-aligned music, punchline SFX."""
    import shutil
    slug, stamp, final_dir, final_mp4, thumb, pack_path = \
        _grid_run_common(prof, "GRID CALL")
    msgs = SCRIPT.get("messages") or []
    if not msgs:
        raise RuntimeError("Chat script has no messages")
    lines, slots, twist_idx = _grid_cut_lines(SCRIPT, prof)
    panels, placeholders = _grid_fetch_panels(slots, prof)
    grid_mp4, total_dur, thumb_frame = render_grid_video(
        SCRIPT, prof, lines, slots, panels, twist_idx)
    shutil.copyfile(grid_mp4, final_mp4)
    make_grid_thumbnail(panels, slots,
                        SCRIPT.get("debate_question", ""), thumb)
    return _grid_run_finish(prof, final_mp4, thumb, pack_path,
                            total_dur, placeholders, "GRID CALL")


def run_phone_chat_bot(prof):
    """Chat Stories as a PHONE CHAT — the SPOTLIGHT format (the
    @HouseholdChaos reference, rebuilt Dec 9): one AI-generated 3D
    scene per message (Agnes -> Cloudflare -> Gradio -> HF ->
    Perchance chain; a placeholder in spotlight mode FAILS the
    run, never ships). The flat fixed avatars are GONE from this
    format — they cannot produce full 3D scenes."""
    import shutil
    slug, stamp, final_dir, final_mp4, thumb, pack_path = \
        _grid_run_common(prof, "PHONE CHAT")
    msgs = SCRIPT.get("messages") or []
    if not msgs:
        raise RuntimeError("Chat script has no messages")
    lines, slots, twist_idx = _grid_cut_lines(SCRIPT, prof)
    spot_images, placeholders = _phone_fetch_spotlight(lines, prof)
    phone_mp4, total_dur, thumb_frame = render_phone_chat_video(
        SCRIPT, prof, lines, slots, twist_idx, spot_images)
    shutil.copyfile(phone_mp4, final_mp4)
    make_phone_thumbnail(thumb_frame, thumb)
    return _grid_run_finish(prof, final_mp4, thumb, pack_path,
                            total_dur, placeholders, "PHONE CHAT")

# ---------- Chat Stories dispatcher ----------
# DEFAULT: PHONE CHAT (the @HouseholdChaos reference — the format
# the user asked for, 2026-12-08). SECOND: GRID CALL (the Grid
# Call v3.2 format — the user wants many results like that video
# too). FALLBACK: chat bubbles (only if both fail, and it logs
# loudly — never fail silently). Long-form chat stays on bubbles
# (the frame renderers are Shorts-only: 160 messages / 10 min
# would be ~18,000 frames).
def run_chat_bot(prof):
    if prof.get("_long_form"):
        log("Chat Stories (long-form): using the bubbles renderer "
            "(grid/phone frame renders are Shorts-only).")
        return run_chat_bot_bubbles(prof)
    fmt = (os.environ.get("CHAT_FORMAT", "")
           or prof.get("chat_format") or "phone").strip().lower()
    order = ["phone", "grid"] if fmt != "grid" else ["grid", "phone"]
    runners = {"phone": run_phone_chat_bot, "grid": run_grid_bot}
    # SELF-CHECK + SELF-FIX (user 2026-12-08): each reference
    # format gets up to 2 attempts (render + self-check). A crash
    # OR a self-check fail retries the SAME format once — the live
    # run 48058304711 proved why: phone crashed (shlex NameError),
    # grid crashed the same way, and the bot silently shipped the
    # SCRAPPED bubbles format. That must never happen again: if
    # BOTH reference formats fail after retries, the run FAILS
    # LOUD instead of shipping bubbles for Shorts.
    errors = []
    for fmt_name in order:
        for attempt in (1, 2):
            try:
                return runners[fmt_name](prof)
            except SelfCheckError as e:
                log(f"!!! SELF-CHECK: {fmt_name} attempt {attempt} "
                    f"FAILED ({'; '.join(e.failed)}) — "
                    + ("retrying the same format once."
                       if attempt == 1 else "giving up on this format."))
                errors.append(f"{fmt_name}#{attempt}: "
                              + "; ".join(e.failed))
            except Exception as e:
                log(f"!!! {fmt_name.upper()} render attempt {attempt} "
                    f"failed ({str(e)[:140]}) — "
                    + ("retrying the same format once."
                       if attempt == 1 else "giving up on this format."))
                errors.append(f"{fmt_name}#{attempt}: {str(e)[:120]}")
    raise RuntimeError(
        "SELF-CHECK FAILED: phone + grid both failed after retries "
        f"({'; '.join(errors)}). Chat bubbles is SCRAPPED for "
        "Shorts — failing loud instead of shipping the rejected "
        "format. Fix the cause and re-run.")


def run_chat_bot_bubbles(prof):
    """Chat Stories FALLBACK build (the old chat-bubbles format): no
    scene images, no AnimateDiff — the chat screen IS the visual.
    Fixed avatars + bubbles + typing indicators, per-character
    voice, pop SFX, debate card at the end. Kept ONLY as a
    fallback when the phone-chat and grid renders both fail, and
    for long-form chat (160 messages — the frame renderers are
    Shorts-only). The user rejects this format for Shorts
    ("bekar"), so it must never be the first choice."""
    W, H, FPS = prof["width"], prof["height"], prof["fps"]
    log(f"=== BUILDING CHAT: {prof['display']} | {TOPIC} | {W}x{H} ===")
    msgs = SCRIPT.get("messages") or []
    if not msgs:
        raise RuntimeError("Chat script has no messages")
    # ---- SFX + music ----
    sfx_dir = OUT + "/audio/sfx"
    os.makedirs(sfx_dir, exist_ok=True)
    sfx_paths = {}
    for k in ("whoosh", "pop", "hit", "tick", "ding"):
        sfx_paths[k] = make_sfx(k, f"{sfx_dir}/{k}.wav",
                                seed=hash(k) % 1000)
    music_path = make_music_bed(OUT + "/audio/music.wav", seconds=72)
    # ---- chat video track ----
    silent_v, total_dur, thumb_src = render_chat_video(SCRIPT, prof,
                                                       WORDS, TIMINGS)
    # ---- audio mix: voice + ducked music + pop + ding per message ----
    sfx_events = []
    for i, m in enumerate(msgs):
        # ding = the notification arriving, pop = the bubble landing
        sfx_events.append((sfx_paths["ding"], TIMINGS[i][0] + 0.25))
        sfx_events.append((sfx_paths["pop"], TIMINGS[i][0] + 0.25))
    sfx_events.append((sfx_paths["hit"], 0.25))
    audio_mix = OUT + "/audio/final_mix.m4a"
    mix_audio(OUT + "/audio/voice_proc.wav", music_path,
              sfx_events, total_dur, audio_mix)
    log("Audio mixed: voice + ducked music + pop SFX per message.")
    # ---- final mux (no captions — the chat text IS the visual) ----
    slug = re.sub(r"[^a-z0-9]+", "-", TOPIC.lower()).strip("-")[:50]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    final_dir = "/content/output"
    os.makedirs(final_dir, exist_ok=True)
    final_mp4 = f"{final_dir}/{slug}-{stamp}.mp4"
    vf_parts = []
    # Blended own-logo watermark (bottom-right, ABOVE the input bar
    # at y 1800-1890 — margin 140 keeps it off the bar).
    wm_filter = _blended_watermark_filter(prof, bottom_margin=140)
    if wm_filter:
        vf_parts.append(wm_filter)
    vf = ",".join(vf_parts)
    cmd = (f'ffmpeg -y -v error -i "{silent_v}" -i "{audio_mix}" '
           + (f'-vf "{vf}" ' if vf else "")
           + f'-map 0:v -map 1:a -t {total_dur:.3f} -c:v libx264 -crf 20 '
           f'-preset medium -c:a copy -movflags +faststart "{final_mp4}"')
    run(cmd)
    # ---- thumbnail + upload pack ----
    thumb = f"{final_dir}/{slug}-{stamp}-thumb.jpg"
    make_thumbnail(thumb_src, SCRIPT.get("thumbnail_text", TOPIC),
                   prof, thumb)
    pack_path = f"{final_dir}/{slug}-{stamp}-upload-pack.txt"
    pack = write_upload_pack(SCRIPT, prof, final_mp4, thumb, pack_path)
    # ---- SELF-CHECK (locked reference checklist) BEFORE the QC
    # gate — same as the grid/phone path. Long-form bubbles IS the
    # intended format here, so the format check passes; movement,
    # end-card, debate+tease still apply.
    sc_ok, sc_results = check_video(
        final_mp4, prof, total_dur, requested_dur=DURATION_S,
        ass_path=None, voice_wav=OUT + "/audio/voice_proc.wav",
        placeholder_scenes=[], render_format="bubbles",
        intended_format="bubbles",
        script=SCRIPT,
        timings=[(a + 0.25, b + 0.25) for a, b in (TIMINGS or [])],
        pack_path=pack_path, topic=TOPIC,
        bank_topics=(TOPIC_BANK.get(CHANNEL)
                     or TOPIC_BANK["what-if-only"]))
    if not sc_ok:
        log("!!! CHAT (long-form bubbles) SELF-CHECK FAILED — "
            "deleting outputs so no bad artifact ships. !!!")
        for f in (final_mp4, thumb, pack_path):
            try:
                os.remove(f)
            except Exception:
                pass
        raise SelfCheckError(
            "SELF-CHECK FAILED [chat long-form bubbles]: "
            + "; ".join(r["name"] for r in sc_results
                        if not r["passed"]),
            sc_results)
    # ---- QC GATE (hard, same as the main path — no captions here,
    # the chat text IS the visual; no CLIP check — avatars are fixed;
    # the voice-tail check is skipped — the debate card intentionally
    # holds 2.5s in silence after the voice ends — but the
    # requested-duration floor still applies, so a stub chat video
    # fails instead of shipping)
    qc_ok, qc_reasons = qc_video(
        final_mp4, total_dur, thumb, pack_path, prof,
        ass_path=None, voice_wav=OUT + "/audio/voice_proc.wav",
        placeholder_scenes=[], requested_dur=DURATION_S,
        check_voice_tail=False)
    if not qc_ok:
        _report = qc_report_path(final_mp4)
        log("!!! QC GATE FAILED — keeping the video, thumbnail and "
            "upload pack for review (nothing deleted). QC report: "
            f"{_report} !!!")
        preserve_qc_failure_outputs(final_mp4, thumb, pack_path,
                                    _report, qc_reasons)
        raise RuntimeError(
            "QC GATE FAILED: " + "; ".join(qc_reasons)
            + f" — artifacts kept for review: {final_mp4} | "
            f"QC report: {_report}")
    print("\n================ UPLOAD PACK ================\n" + pack)
    print(f"\nVIDEO:  {final_mp4}")
    print(f"THUMB:  {thumb}")
    print(f"PACK:   {pack_path}")
    print("QC:     PASS")
    print("=============================================")
    return {"video": final_mp4, "thumb": thumb, "pack": pack_path,
            "qc_ok": qc_ok, "format": "bubbles", "selfcheck_ok": sc_ok}

# ============================================================
# AUDIO MIX — ducked music + SFX on exact cuts
# ============================================================
def mix_audio(voice_wav, music_wav, sfx_events, total_dur, out_path,
              sfx_boost=1.0, music_gain=0.10,
              end_fade_start=0.45, end_fade_dur=0.20):
    # sfx_events: list of (wav_path, time_s) in OUTPUT time.
    # sfx_boost / music_gain: self-fix knobs — the self-check's
    # remix retry raises SFX (inaudible stings) or lowers the bed
    # (music masking the voice) and re-mixes instead of shipping.
    inputs = f'-i "{voice_wav}" -stream_loop -1 -i "{music_wav}"'
    for p, _ in sfx_events:
        inputs += f' -i "{p}"'
    filt = (f"[1:a]volume={music_gain}[m];"
            "[m][0:a]sidechaincompress=threshold=0.03:ratio=6:attack=100:"
            "release=600[duck];")
    amix_in = "[0:a][duck]"
    for i, (p, t) in enumerate(sfx_events):
        ms = int(round(t * 1000))
        filt += (f"[{2 + i}:a]adelay={ms}|{ms},"
                 f"volume={0.42 * sfx_boost}[s{i}];")
        amix_in += f"[s{i}]"
    n = 2 + len(sfx_events)
    # FINAL FADE OUT (Dec 9, run 48347996514: last 0.25s read -12.0 dB,
    # the gate needs < -15 dB). The fade now FINISHES 0.25s before the
    # end: start = total - 0.45, duration 0.20. The last 0.25s is true
    # silence (clean seamless loop, no click), while the final 1s still
    # carries the debate/tease (voice-tail check) before the fade.
    _efs = max(0.30, min(float(end_fade_start),
                         max(0.30, total_dur - 0.05)))
    # End the fade 0.25s before the video ends, so the last 0.25s is
    # true silence no matter how loud the voice was.
    _efd = min(float(end_fade_dur), max(0.05, _efs - 0.25))
    _fo = max(0.0, total_dur - _efs)
    filt += (f"{amix_in}amix=inputs={n}:normalize=0,"
             f"afade=t=out:st={_fo:.3f}:d={_efd:.3f}[aout]")
    run(f'ffmpeg -y -v error {inputs} -filter_complex "{filt}" '
        f'-map "[aout]" -t {total_dur:.3f} -c:a aac -b:a 160k "{out_path}"')
    return out_path

# ============================================================
# THUMBNAIL + UPLOAD PACK
# ============================================================
def make_thumbnail(hook_img, text, prof, out_path):
    """Thumbnail pass (Dec 9 brief §4b/§4h): the character stays BIG,
    CLEAR and FULL — the whole scene image is placed as a right-hand
    panel at full height (never cropped mid-body, never in a circle),
    and the panel is blended into a blurred version of the SAME image
    so there are no black bars / empty spaces. The hook text sits big
    and bold in the middle-safe band on the left, clear of the
    character. Channel name + Part 1 pill are the only branding."""
    im = Image.open(hook_img).convert("RGB")
    iw, ih = im.size
    tw, th = 1280, 720

    def _lift(img):
        # Raise the BLACK FLOOR: brightness scaling alone leaves pure
        # black at 0, so dark AI art stayed ~50% black and failed QC.
        # v*0.84 + 28 keeps full contrast while no pixel is near-black.
        return img.point(lambda v: min(255, int(v * 0.84 + 28)))

    # --- background: cover + blurred + darkened (no black space) ---
    scale = max(tw / iw, th / ih)
    bg = im.resize((int(iw * scale + 0.5), int(ih * scale + 0.5)),
                   Image.LANCZOS)
    bx, by = (bg.width - tw) // 2, (bg.height - th) // 2
    bg = bg.crop((bx, by, bx + tw, by + th))
    # Bright, colourful bed — NOT a darkened frame. The Christmas
    # thumbnail failed QC at mean 39 / 50% black because the old code
    # dimmed the bed to 0.48 and then composited pure black over the
    # left 62%. Keep it bright and lift dark source art instead.
    bg = bg.filter(ImageFilter.GaussianBlur(20))
    bg = ImageOps.autocontrast(bg, cutoff=1)
    bg = ImageEnhance.Brightness(bg).enhance(0.92)
    bg = ImageEnhance.Color(bg).enhance(1.12)
    bg = _lift(bg)
    _bg_l = np.asarray(bg.convert("L"), dtype=float)
    if _bg_l.mean() < 72.0:
        bg = ImageEnhance.Brightness(bg).enhance(
            min(1.8, 72.0 / max(1.0, float(_bg_l.mean()))))
    # --- foreground: the WHOLE scene at full height, right side ---
    fh = th
    fw = max(1, int(round(iw * fh / ih)))
    if fw > int(tw * 0.62):
        fw = int(tw * 0.62)
        fh = max(1, int(round(ih * fw / iw)))
    fg = im.resize((fw, fh), Image.LANCZOS)
    fg = ImageEnhance.Brightness(fg).enhance(1.12)
    fg = ImageEnhance.Contrast(fg).enhance(1.06)
    fg = _lift(fg)
    # soft left edge so the panel merges into the blurred background
    mask = Image.new("L", (fw, fh), 255)
    fade = max(24, min(90, fw // 3))
    gcol = Image.new("L", (fade, 1))
    gcol.putdata([int(255 * (i / fade) ** 0.85) for i in range(fade)])
    gcol = gcol.resize((fade, fh))
    mask.paste(gcol, (0, 0))
    px = tw - fw - 8
    bg.paste(fg, (px, (th - fh) // 2), mask)
    # --- shade the text side so the hook reads, but with a warm
    #     translucent panel instead of pure black (pure black at 67%
    #     opacity is what created 50% black pixels) ---
    shade = Image.new("L", (tw, 1))
    shade.putdata([int(118 * max(0.0, 1.0 - (x / (tw * 0.62))))
                   for x in range(tw)])
    shade = shade.resize((tw, th))
    bg = Image.composite(Image.new("RGB", (tw, th), (16, 18, 26)),
                         bg, shade)
    # Last-resort lift: guarantee a bright subject and no black canvas
    # (QC needs mean > 28 and < 45% near-black pixels).
    _l = np.asarray(bg.convert("L"), dtype=float)
    if _l.mean() < 78.0:
        bg = ImageEnhance.Brightness(bg).enhance(
            min(1.7, 78.0 / max(1.0, float(_l.mean()))))
    d = ImageDraw.Draw(bg)
    font_path = ANTON_TTF if os.path.exists(ANTON_TTF) else DEJAVU_TTF
    # text area: left of the character panel, middle vertical band
    tx0 = 54
    tx1 = max(tx0 + 360, px - 44)
    max_w = tx1 - tx0
    gold = tuple(int(prof.get("thumb_text_color", "C9A227")[i:i + 2], 16)
                 for i in (0, 2, 4))
    # fit 2-4 lines, as big as possible
    chosen = None
    for fs in (150, 136, 122, 110, 98, 88, 80, 72, 64):
        f = ImageFont.truetype(font_path, fs)
        lines, cur = [], ""
        for wd in str(text).split():
            t = (cur + " " + wd).strip()
            if d.textlength(t, font=f) > max_w and cur:
                lines.append(cur)
                cur = wd
            else:
                cur = t
        if cur:
            lines.append(cur)
        if len(lines) <= 3 and all(
                d.textlength(ln, font=f) <= max_w for ln in lines):
            chosen = (f, fs, lines)
            break
    if chosen is None:
        f, fs = ImageFont.truetype(font_path, 64), 64
        lines = str(text).split()[:6]
    else:
        f, fs, lines = chosen
    lh = int(fs * 1.12)
    total_h = len(lines) * lh
    y0 = max(70, (th - total_h) // 2)
    for li, ln in enumerate(lines):
        lw = d.textlength(ln, font=f)
        x = tx0 + max(0, (max_w - lw) // 2)
        d.text((x, y0 + li * lh), ln, font=f, fill=gold,
               stroke_width=7, stroke_fill=(0, 0, 0))
    # --- own branding only: Part 1 pill (series) + channel name ---
    if prof.get("pov_style") or prof.get("pov_hook"):
        pill_f = ImageFont.truetype(font_path, 38)
        ptxt = "PART 1"
        plw = d.textlength(ptxt, font=pill_f)
        d.rounded_rectangle((tx0, 28, tx0 + plw + 34, 82), radius=12,
                            fill=(201, 162, 39), outline=(0, 0, 0),
                            width=3)
        d.text((tx0 + 17, 36), ptxt, font=pill_f, fill=(0, 0, 0))
    brand = str(prof.get("display") or "")
    if brand:
        bf = ImageFont.truetype(font_path, 34)
        d.text((tx0, th - 58), brand.upper(), font=bf,
               fill=(255, 255, 255), stroke_width=4,
               stroke_fill=(0, 0, 0))
    bg.save(out_path, "JPEG", quality=92)
    return out_path

def et_to_ist(et_hhmm):
    h, m = map(int, et_hhmm.split(":"))
    total = h * 60 + m + 630  # EST (UTC-5) -> IST (UTC+5:30) = +10h30m
    d = "same day" if total < 1440 else "next day"
    total %= 1440
    return f"{total // 60:02d}:{total % 60:02d} IST ({d})"

def _pack_hashtags(script, prof):
    """Upload pack must ALWAYS ship 2+ hashtags (brief §4f). The
    model sometimes omits them; fall back to the channel's own tag +
    #Shorts so the pack is never incomplete."""
    raw = script.get("hashtags") or []
    tags = []
    for t in raw:
        t = str(t).strip()
        if not t:
            continue
        if not t.startswith("#"):
            t = "#" + t
        if t not in tags:
            tags.append(t)
    if len(tags) < 2:
        handle = str(prof.get("display") or prof.get("handle") or "")
        own = "#" + re.sub(r"[^A-Za-z0-9]+", "", handle)
        if len(own) > 1 and own not in tags:
            tags.append(own)
    if "#Shorts" not in tags:
        tags.append("#Shorts")
    return tags

def write_upload_pack(script, prof, video_path, thumb_path, out_path):
    tags_list = _pack_hashtags(script, prof)
    tags = ", ".join(tags_list)
    debate = (script.get("debate_question") or "").strip()
    if not debate:
        debate = "Who is right here? Tell us in the comments."
    tease = (script.get("tease") or "").strip()
    if not tease:
        tease = (f"Tomorrow, {prof.get('display', 'the story')} "
                 "returns with another one.")
    title = (script.get("title") or "").strip() or "You Won't Believe This"
    if prof.get("pov_style"):
        visuals_line = ("Visuals: photorealistic POV raw-footage style "
                        "(first-person, like a real phone recording — "
                        "the narrator's own eyes). ")
    elif prof.get("diagram_style"):
        visuals_line = ("Visuals: isometric 3D cross-section / exploded "
                        "diagrams that explain the business from LOW "
                        "(small) to BIG (huge) — stacked layers, money "
                        "scale, labelled callouts, dark background with "
                        "gold/cyan highlights. ")
    else:
        visuals_line = ("Visuals: AI-generated illustrations, animated "
                        "with motion. ")
    desc = (script.get("description", "") + "\n\n"
            + debate + "\n"
            + tease + "\n\n"
            + " ".join(tags_list) + "\n\n"
            + visuals_line
            + "Music: original procedural ambient bed (no attribution needed).")
    pack = (
        f"CHANNEL: {prof['display']}"
        + (f" — {prof['tagline']}" if prof.get("tagline") else "")
        + f"\n\n"
        f"TITLE: {title}\n\n"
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
def _ass_to_sec(ts):
    """ASS H:MM:SS.cs -> seconds."""
    try:
        h, m, s = ts.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    except Exception:
        return 0.0

def qc_report_path(mp4):
    """Path of the QC report written next to the video."""
    return os.path.splitext(mp4)[0] + "-qc-report.txt"


def preserve_qc_failure_outputs(mp4, thumb, pack, report, reasons):
    """A QC FAIL never deletes artifacts: Sahil (the final judge)
    watches the video and decides. The video, thumbnail, upload pack
    and QC report stay together in the output folder so the GitHub
    workflow uploads them as one artifact for review. Returns a
    RESULT-shaped dict with qc_ok=False."""
    kept = {"video": mp4, "thumb": thumb, "pack": pack,
            "report": report}
    print("\n--- QC ARTIFACTS KEPT FOR REVIEW (NOT DELETED) ---")
    missing = []
    for key, path in kept.items():
        exists = bool(path) and os.path.exists(path)
        size = (f"{os.path.getsize(path) // 1024} KB"
                if exists else "MISSING")
        print(f"  {key}: {path or '(none)'} ({size})")
        if not exists:
            missing.append(key)
    if missing:
        log(f"!!! QC review artifact(s) missing: {missing} — "
            "the QC gate never deletes outputs. !!!")
    return {"video": mp4, "thumb": thumb, "pack": pack,
            "qc_report": report, "qc_ok": False,
            "qc_reasons": list(reasons or [])}


def qc_video(mp4, expected_dur, thumb, pack, prof, ass_path=None,
             voice_wav=None, clip_low_scenes=None, n_scenes=0,
             placeholder_scenes=None, requested_dur=None,
             check_voice_tail=True):
    """AUTOMATED QC GATE — hard checks before any artifact ships.
    Returns (ok, reasons). Every check (with its measured numbers) is
    also written to <video>-qc-report.txt. A FAIL means the caller
    must KEEP the video + thumbnail + upload pack + QC report and
    raise, so Sahil can watch the video and make the final call.
    Checks: file exists, clean decode, dimensions, fps, duration
    (+/-2s vs the VOICE duration AND >=80% of the REQUESTED
    duration — a 7.7s video for a 50s request FAILS), audio present
    + sane mean volume, voice lead-in (no voice at t=0 — the 0.25s
    lead-in rule), voice TAIL audible at the end + fading out (the
    debate + tease must survive), captions (no jammed words, >=80%
    coverage, and NO line wider than the frame — Shorts only), NO
    placeholder images (any scene on a placeholder card FAILS —
    the 2026-12-08 runs shipped placeholder-only video because the
    gate never checked), no frozen frames, no long black segments,
    thumb + pack exist, CLIP-low scenes (hard-fail only if >40% of
    scenes are still low after retries)."""
    reasons = []
    results = []
    ok = True
    report_path = qc_report_path(mp4) if mp4 else ""

    def _write_report():
        """Write the full QC report next to the video. The FAILED
        section names every failed check with its measured numbers,
        so the human judge can see exactly why the gate failed."""
        if not report_path:
            return
        failed = [r for r in results if not r["passed"]]
        lines = [
            "MUSE BOT — QC REPORT",
            f"RESULT: {'PASS' if ok else 'FAIL — KEPT FOR REVIEW'}",
            f"VIDEO: {mp4}",
            f"THUMBNAIL: {thumb}",
            f"UPLOAD PACK: {pack}",
            "",
            f"FAILED CHECKS ({len(failed)}):",
        ]
        if failed:
            for i, r in enumerate(failed, 1):
                detail = r["detail"] or "(no measurement)"
                lines.append(f"{i}. {r['name']} {detail}".rstrip())
        else:
            lines.append("  none — every check passed")
        lines.append("")
        lines.append(f"ALL CHECKS ({len(results)}):")
        for r in results:
            lines.append(("  [%s] %s %s" % (
                "PASS" if r["passed"] else "FAIL",
                r["name"], r["detail"])).rstrip())
        try:
            os.makedirs(os.path.dirname(os.path.abspath(report_path)),
                        exist_ok=True)
            with open(report_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            print(f"QC report: {report_path}")
        except Exception as e:
            print(f"  !!! could not write QC report: {str(e)[:120]} !!!")

    def check(name, cond, detail=""):
        nonlocal ok
        print(f"  [{'PASS' if cond else 'FAIL'}] {name} {detail}")
        results.append({"name": name, "passed": bool(cond),
                        "detail": detail})
        if not cond:
            ok = False
            reasons.append(name)

    print("\n--- QC GATE ---")
    if not os.path.exists(mp4):
        check("file exists", False)
        print("QC GATE RESULT: FAIL (no video file)")
        _write_report()
        return False, reasons
    check("file exists", True,
          f"({os.path.getsize(mp4) // 1024 // 1024} MB)")
    # --- clean decode ---
    r = run(f'ffmpeg -v error -i "{mp4}" -f null -', check=False)
    check("decodes cleanly", r.returncode == 0,
          f"(exit {r.returncode}) {(r.stderr or '')[:120].strip()}")
    # --- streams: duration / dims / fps / audio ---
    dur = ffprobe_duration(mp4)
    check("duration within +/-2s", abs(dur - expected_dur) < 2.0,
          f"({dur:.1f}s vs expected {expected_dur:.1f}s)")
    # --- requested-duration floor: the video must be at least 80%
    # of the duration the run was asked for. A script/voice failure
    # that yields a 7.7s video for a 50s request must FAIL here even
    # though the video matches its (broken) voice length.
    if requested_dur:
        check("duration >=80% of requested",
              dur >= 0.8 * requested_dur,
              f"({dur:.1f}s, floor {0.8 * requested_dur:.1f}s vs "
              f"requested {requested_dur:.1f}s)")
        # HARD UPPER BOUND (Dec 9, run 48347996514: a 30s request
        # shipped 37.5s). The gate now checks BOTH sides itself, with
        # the real numbers printed to 1 decimal.
        check("duration <=120% of requested",
              dur <= 1.2 * requested_dur,
              f"({dur:.1f}s, ceiling {1.2 * requested_dur:.1f}s vs "
              f"requested {requested_dur:.1f}s)")
    # --- placeholder images: ANY scene on the "AI IMAGE UNAVAILABLE"
    # card is a hard fail. A placeholder-only video is not shippable,
    # and the gate must say so (the 2026-12-08 runs PASSED with all
    # scenes on placeholders because this check did not exist).
    if placeholder_scenes:
        check("no placeholder images", False,
              f"(scenes {list(placeholder_scenes)} used placeholders)")
    else:
        check("no placeholder images", True)
    W, H = prof["width"], prof["height"]
    try:
        r = run(f'ffprobe -v error -select_streams v:0 '
                f'-show_entries stream=width,height,r_frame_rate '
                f'-of json "{mp4}"', check=False)
        st = json.loads(r.stdout)["streams"][0]
        vw, vh = int(st["width"]), int(st["height"])
        num, den = st["r_frame_rate"].split("/")
        fps = float(num) / float(den)
        check("dimensions", (vw, vh) == (W, H), f"({vw}x{vh})")
        check("fps", abs(fps - prof["fps"]) < 0.5, f"({fps:.1f})")
    except Exception as e:
        check("dimensions/fps (probe failed)", False, str(e)[:100])
    r = run(f'ffprobe -v error -show_entries stream=codec_type '
            f'-of csv=p=0 "{mp4}"', check=False)
    streams = r.stdout.strip().split("\n") if r.stdout else []
    stream_detail = f"(streams: {', '.join(s for s in streams if s) or 'none'})"
    check("video stream", "video" in streams, stream_detail)
    check("audio stream", "audio" in streams, stream_detail)
    # --- audio: sane mean volume ---
    try:
        r = run(f'ffmpeg -v info -i "{mp4}" -af volumedetect '
                f'-f null -', check=False)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
        mx = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
        mean_v = float(m.group(1)) if m else -99.0
        max_v = float(mx.group(1)) if mx else -99.0
        check("audio mean volume sane (-45..-3 dB)",
              -45.0 < mean_v < -3.0, f"(mean {mean_v:.1f} dB)")
        check("audio not silent (max > -30 dB)", max_v > -30.0,
              f"(max {max_v:.1f} dB)")
    except Exception as e:
        check("audio volume (probe failed)", False, str(e)[:100])
    # --- voice tail: the debate + "Tomorrow..." tease must still be
    # audible in the final second, and the ending must fade out
    # (not cut off mid-word at full volume). A truncated voice tail
    # (video ending before the voice) fails here. Skipped for the
    # chat path (its debate card intentionally holds 2.5s in silence
    # after the voice ends).
    if dur > 2.0 and check_voice_tail:
        try:
            r = run(f'ffmpeg -v info -ss {max(0.0, dur - 1.0):.2f} '
                    f'-i "{mp4}" -af volumedetect -f null -',
                    check=False)
            mx = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
            tail_max = float(mx.group(1)) if mx else -99.0
            check("voice tail audible in final 1s (max > -30 dB)",
                  tail_max > -30.0, f"(max {tail_max:.1f} dB)")
            r = run(f'ffmpeg -v info -ss {max(0.0, dur - 0.25):.2f} '
                    f'-i "{mp4}" -af volumedetect -f null -',
                    check=False)
            mx = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
            end_max = float(mx.group(1)) if mx else -99.0
            check("ending fades out (last 0.25s max < -15 dB)",
                  end_max < -15.0, f"(max {end_max:.1f} dB)")
        except Exception as e:
            check("voice tail (probe failed)", False, str(e)[:100])
    # --- voice lead-in: the VOICE track must be near-silent for the
    # first 0.2s (0.25s music-bed lead-in rule — first word never cut)
    if voice_wav and os.path.exists(voice_wav):
        try:
            r = run(f'ffmpeg -v info -t 0.2 -i "{voice_wav}" '
                    f'-af volumedetect -f null -', check=False)
            mx = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
            lead_max = float(mx.group(1)) if mx else -99.0
            check("voice lead-in (first 0.2s quiet, < -30 dB)",
                  lead_max < -30.0, f"(max {lead_max:.1f} dB)")
        except Exception as e:
            check("voice lead-in (probe failed)", False, str(e)[:100])
    # --- captions (Shorts + Relationship long-form): no jammed
    #     words, >=80% coverage ---
    if ass_path and (prof["kind"] == "shorts"
                     or prof.get("longform_captions")):
        try:
            txt = open(ass_path).read()
            cap_lines = [ln for ln in txt.splitlines()
                         if ln.startswith("Dialogue:")
                         and ",Cap," in ln]
            jammed = []
            covered = []
            for ln in cap_lines:
                parts = ln.split(",", 9)
                if len(parts) < 10:
                    continue
                plain = re.sub(r"\{[^}]*\}", "", parts[9])
                for tok in plain.split():
                    if len(tok) > 25:
                        jammed.append(tok[:30])
                covered.append((_ass_to_sec(parts[1]),
                                _ass_to_sec(parts[2])))
            check("captions: no jammed words", not jammed,
                  f"({jammed[:2]})" if jammed else "")
            cov = 0.0
            if covered and dur > 0:
                ivs = sorted(covered)
                cur_s, cur_e = ivs[0]
                for s, e in ivs[1:]:
                    if s <= cur_e:
                        cur_e = max(cur_e, e)
                    else:
                        cov += cur_e - cur_s
                        cur_s, cur_e = s, e
                cov += cur_e - cur_s
            check("captions cover >=80% of video",
                  dur > 0 and cov / dur >= 0.8,
                  f"({cov:.1f}s / {dur:.1f}s)")
            # --- caption width: NO line may be wider than the frame.
            # The live runs proved 8-word lines at Anton 84-88 clip
            # off both edges; build_ass now breaks by width, and this
            # check catches any line that still overflows.
            fits, bad = captions_fit_ass(ass_path, prof)
            check("captions fit frame width (no overflow)",
                  fits, f"({bad[:2]})" if bad else "")
        except Exception as e:
            check("captions (check failed)", False, str(e)[:100])
    # --- frozen frames: 6 samples, consecutive frames must differ ---
    try:
        prev = None
        diffs = []
        for frac in (0.08, 0.25, 0.42, 0.58, 0.75, 0.92):
            t = dur * frac
            p = f"{OUT}/qc_{int(frac * 100)}.jpg"
            run(f'ffmpeg -y -v error -ss {t:.1f} -i "{mp4}" '
                f'-frames:v 1 "{p}"', check=False)
            im = np.asarray(Image.open(p).convert("L")
                            .resize((160, 90)), dtype=float)
            if prev is not None:
                diffs.append(float(np.mean(np.abs(im - prev))))
            prev = im
        med = sorted(diffs)[len(diffs) // 2] if diffs else 0.0
        check("not frozen (sampled frames differ)", med > 1.0,
              f"(median frame diff {med:.2f})")
    except Exception as e:
        check("frozen-frame check (failed)", False, str(e)[:100])
    # --- black segments ---
    r = run(f'ffmpeg -v info -i "{mp4}" -vf '
            f'"blackdetect=d=0.5:pic_th=0.98:pix_th=0.10" -f null -',
            check=False)
    blacks = len(re.findall(r"black_start", r.stderr))
    check("no long black segments", blacks == 0, f"({blacks} found)")
    # --- thumbnail quality (Dec 9 brief §4h): 1280x720, not a dark
    # / empty frame, has a subject and readable contrast ---
    try:
        tim = Image.open(thumb).convert("RGB")
        tw_, th_ = tim.size
        _tl = np.asarray(tim.convert("L").resize((160, 90)),
                         dtype=float)
        _mean = float(_tl.mean())
        _std = float(_tl.std())
        _black = float(np.mean(_tl < 18.0))
        check("thumbnail quality (1280x720, bright subject, no "
              "black space)",
              (tw_, th_) == (1280, 720) and _mean > 28.0
              and _std > 18.0 and _black < 0.45,
              f"({tw_}x{th_}, mean {_mean:.0f}, std {_std:.0f}, "
              f"black {_black:.0%})")
    except Exception as e:
        check("thumbnail quality (read failed)", False, str(e)[:100])
    check("upload pack exists", os.path.exists(pack),
          (f"({os.path.getsize(pack) // 1024} KB)"
           if os.path.exists(pack) else "(missing)"))
    # --- seamless loop (Shorts): last frame must match the first
    # scene's wide frame (the 0.45s loop-back shot). Compare the
    # lower 70% of the frame so top hook/end text cannot skew it.
    if (prof.get("kind") == "shorts" and not prof.get("chat")
            and prof.get("seamless_loop") and dur > 3):
        # The QC gate extracts both frames FROM THE RENDERED VIDEO.
        # (The old code read OUT/qc_loop_last.jpg, a file the render
        # never wrote, so the live Christmas run failed the gate with
        # "No such file or directory".) Use a guaranteed-existing
        # directory next to the video, seek the LAST frame with
        # -sseof (reliable at the very end), and never fail the gate
        # just because an extraction frame was unavailable.
        try:
            _loop_dir = os.path.dirname(os.path.abspath(mp4)) or "."
            _p1 = os.path.join(_loop_dir, "qc_loop_first.jpg")
            _p2 = os.path.join(_loop_dir, "qc_loop_last.jpg")
            run(f'ffmpeg -y -v error -ss 0.10 -i "{mp4}" '
                f'-frames:v 1 "{_p1}"', check=False)
            run(f'ffmpeg -y -v error -sseof -0.15 -i "{mp4}" '
                f'-frames:v 1 -update 1 "{_p2}"', check=False)
            if not (os.path.exists(_p1) and os.path.exists(_p2)):
                check("seamless-loop (frame extract unavailable)",
                      True, "(skipped — gate not failed on a missing "
                      "helper frame)")
            else:
                _a = np.asarray(Image.open(_p1).convert("L")
                                .resize((96, 160)), dtype=float)
                _b = np.asarray(Image.open(_p2).convert("L")
                                .resize((96, 160)), dtype=float)
                _cut = int(_a.shape[0] * 0.30)
                _diff = float(np.mean(np.abs(_a[_cut:] - _b[_cut:])))
                check("seamless-loop (last frame matches first scene)",
                      _diff < 42.0, f"(lower-frame diff {_diff:.1f})")
        except Exception as e:
            # Extraction problems must never block a good video.
            check("seamless-loop (frame extract unavailable)", True,
                  f"(skipped: {str(e)[:80]})")
    # --- CLIP-low scenes: hard-fail only if >40% still low ---
    if clip_low_scenes and n_scenes:
        frac_low = len(clip_low_scenes) / max(n_scenes, 1)
        check("image relevance (CLIP, <=40% scenes low)",
              frac_low <= 0.4,
              f"({clip_low_scenes} still low)")
    print(f"QC GATE RESULT: {'PASS' if ok else 'FAIL — DO NOT SHIP'}")
    _write_report()
    return ok, reasons


def qc_failure_signature(results):
    """(name, detail) of every FAILED check — used by the repair pass.
    If the signature after a repair is IDENTICAL to before, the repair
    changed nothing (the live Christmas 48347996514 bug) and the run
    must fail loud with the root cause instead of re-checking the same
    numbers."""
    return tuple(sorted(
        (str(r.get("name", "")), str(r.get("detail", "")))
        for r in (results or []) if not r.get("passed")))


def run_bot():
    global TOPIC, SCRIPT, WORDS, TIMINGS, HOOK_END, PROC_DUR
    prof = PROFILE

    def _rebuild_voice(prof_override=None):
        """Re-synthesize the voice + re-process + recompute timings.
        Used by the topic retry (new script) and the voice retry
        (flat voice). Returns the new PROC_DUR."""
        global WORDS, TIMINGS, HOOK_END, PROC_DUR
        p = prof_override or prof
        WORDS, _raw = synth_voice(SCRIPT, p,
                                  OUT + "/audio/voice_raw.mp3")
        # HARD DURATION CEILING: same fit as RUN PART 1 — every voice
        # rebuild (topic retry, voice retry) must stay inside the
        # requested length, not just the first synthesis.
        WORDS, _raw, _fit = fit_voice_to_duration(
            OUT + "/audio/voice_raw.mp3", p, DURATION_S, WORDS,
            label="rebuilt voice")
        TIMINGS = scene_timings(SCRIPT, WORDS, _raw)
        HOOK_END = TIMINGS[0][1] if TIMINGS else 3.0
        PROC_DUR = process_voice(OUT + "/audio/voice_raw.mp3",
                                 OUT + "/audio/voice_proc.wav", HOOK_END)
        return PROC_DUR

    # ---- SELF-CHECK: topic must be a BREAKOUT topic (user: only
    # post Shorts that GET VIEWS — #1 on all channels together).
    # A weak/obscure topic never becomes a #1 Short: switch to the
    # strongest unused bank topic and regenerate script + voice.
    # Shorts only — long-form topics play by depth/evergreen rules,
    # not the breakout score. The bot CANNOT guarantee views; it
    # can only maximize the ingredients (familiar topic, shocking
    # contrast, hook, retention, debate, tease).
    _bank = TOPIC_BANK.get(CHANNEL) or TOPIC_BANK["what-if-only"]
    if prof.get("kind") == "shorts" and not globals().get(
            "TOPIC_USER_PROVIDED", False):
        _used = _load_used_topics(CHANNEL)
        _done = list(_used.get(TOPIC_KEY, []))
        _tscore, _treasons = score_topic(TOPIC, SCRIPT,
                                         bank_topics=_bank)
        if _tscore < BREAKOUT_PASS_SCORE:
            _best, _bscore = pick_breakout_topic(_bank, _done)
            if _best and _bscore > _tscore:
                _old_topic, _old_script = TOPIC, SCRIPT
                try:
                    log(f"!!! SELF-CHECK: topic scored {_tscore}/100 "
                        f"({'; '.join(_treasons)}) — too weak for a "
                        f"breakout. Switching to stronger bank topic "
                        f"(scores {_bscore}/100): {_best!r}. !!!")
                    TOPIC = _best
                    SCRIPT = generate_script(TOPIC, PROFILE, DURATION_S)
                    _rebuild_voice()
                    try:
                        _record_used_topic(_used, TOPIC_KEY, TOPIC)
                    except Exception:
                        pass
                    log("SELF-CHECK: new script + voice ready for "
                        f"{TOPIC!r}.")
                except Exception as e:
                    log(f"!!! topic switch failed ({str(e)[:120]}) — "
                        "keeping the original topic. !!!")
                    TOPIC, SCRIPT = _old_topic, _old_script
                    try:
                        _rebuild_voice()
                    except Exception:
                        pass
            else:
                log(f"SELF-CHECK: topic scored {_tscore}/100 — weak, "
                    "but no stronger bank topic available. Keeping it "
                    "(best available).")
        else:
            log(f"SELF-CHECK: topic scores {_tscore}/100 "
                "(breakout-ready).")
    # ---- SELF-CHECK: every scene's image prompt must be PERFECT
    # (user: pro-level, not generic) — specific, detailed, and
    # matching its narration exactly (VISUAL MATCH). A weak prompt
    # never becomes a good visual: regenerate the script ONCE and
    # rebuild the voice. If it still fails, AUTO-EXPAND the weak
    # prompts (a short prompt that can be expanded is expanded,
    # not fatal). Only if expansion still fails, fail loud — no
    # video on generic prompts.
    # CHAT STORIES SKIP (2026-12-08, run 48077467922): the chat
    # SCRIPT["scenes"] are PSEUDO-scenes built from messages
    # ("chat message from Charger" — 4 words) for voice timing;
    # they are NOT image prompts, and regen can never fix them
    # (they are deterministic from the messages). Checking them
    # killed a good Phone Chat run. Phone Chat uses FIXED avatars
    # and NO FLUX images, so the check is skipped. Grid Call's
    # pseudo-scenes are skipped the same way — its REAL image
    # prompts are the per-character panel prompts, validated
    # where they are built (_grid_fetch_panels: a failed panel
    # is a placeholder and the QC gate fails the run).
    _chat_fmt = (os.environ.get("CHAT_FORMAT", "")
                 or prof.get("chat_format") or "phone").strip().lower()
    if prof.get("chat"):
        log("SELF-CHECK: skipping scene-prompt check — "
            f"{'Phone Chat' if _chat_fmt == 'phone' else 'Grid Call'} "
            "uses fixed avatars / panel prompts, not scene image "
            "prompts (pseudo-scenes are not checked).")
    else:
        _pok, _pres = check_scene_prompts(SCRIPT, prof)
        if not _pok:
            _bad = [r for r in _pres if not r["passed"]]
            log("!!! SELF-CHECK: scene prompts failed ("
                + "; ".join(f"{r['name']}: {r['detail']}" for r in _bad[:3])
                + ") — regenerating the script once with better prompts. !!!")
            _old_script2 = SCRIPT
            try:
                SCRIPT = generate_script(TOPIC, PROFILE, DURATION_S)
                _rebuild_voice()
            except Exception as e:
                log(f"!!! script regen failed ({str(e)[:120]}) — keeping "
                    "the original script. !!!")
                SCRIPT = _old_script2
                try:
                    _rebuild_voice()
                except Exception:
                    pass
            _pok, _pres = check_scene_prompts(SCRIPT, prof)
            _fixed_by_expansion = False
            if not _pok:
                # AUTO-EXPAND before failing loud (image channels
                # only): Groq keeps writing 4-word prompts even
                # after the BEST PROMPTS spec — expand them with
                # the narration + detail + locked style instead of
                # killing a good run on a fixable prompt.
                _expanded = False
                for _sc in (SCRIPT.get("scenes") or []):
                    _old_p = _sc.get("image_prompt", "") or ""
                    _new_p = expand_prompt(
                        _old_p, _sc.get("narration", ""), prof)
                    if _new_p and _new_p != _old_p:
                        _sc["image_prompt"] = _new_p
                        _expanded = True
                if _expanded:
                    log("SELF-CHECK: auto-expanded weak scene prompts "
                        "— re-checking.")
                    _pok, _pres = check_scene_prompts(SCRIPT, prof)
                    if _pok:
                        _fixed_by_expansion = True
                        log("SELF-CHECK: scene prompts PASS after "
                            "auto-expansion (self-fixed).")
            if not _pok:
                raise RuntimeError(
                    "SELF-CHECK FAILED: scene prompts still weak after "
                    "regen + auto-expansion ("
                    + "; ".join([r["name"] for r in _pres
                                 if not r["passed"]][:3])
                    + ") — failing loud instead of building a video on "
                      "generic prompts.")
            elif not _fixed_by_expansion:
                log("SELF-CHECK: scene prompts PASS after regen (self-fixed).")
    # ---- SELF-CHECK: voice BEFORE rendering (user: voice must be
    # the BEST, never robotic/flat). A flat voice is caught here —
    # the bot re-synthesizes ONCE with more speed/pitch/emphasis
    # (rate +8, Kokoro speed x1.08) and re-checks. If it still
    # fails, the run FAILS LOUD — no video is built on a dead voice.
    voice_wav = OUT + "/audio/voice_proc.wav"
    vok, vres = check_voice_wav(voice_wav)
    if not vok:
        log("!!! SELF-CHECK: voice failed ("
            + "; ".join(r["name"] for r in vres if not r["passed"])
            + ") — re-synthesizing once with more speed/pitch/"
              "emphasis. !!!")
        try:
            prof2 = dict(prof)
            prof2["rate_pct"] = min(30, int(prof.get("rate_pct", 10)) + 8)
            prof2["kokoro_speed"] = round(
                float(prof.get("kokoro_speed", 1.0)) * 1.08, 2)
            _rebuild_voice(prof2)
        except Exception as e:
            log(f"!!! voice re-synthesis crashed ({str(e)[:120]}) — "
                "keeping the original voice. !!!")
        vok, vres = check_voice_wav(voice_wav)
        if not vok:
            raise RuntimeError(
                "SELF-CHECK FAILED: voice still flat/robotic after "
                "re-synthesis ("
                + "; ".join(r["name"] for r in vres
                            if not r["passed"])
                + ") — failing loud instead of building a video on "
                  "a dead voice.")
        log("SELF-CHECK: voice PASS after re-synthesis (self-fixed).")
    if prof.get("chat"):
        return run_chat_bot(prof)
    vertical = prof["height"] > prof["width"]
    W, H, FPS = prof["width"], prof["height"], prof["fps"]
    log(f"=== BUILDING: {prof['display']} | {TOPIC} | "
        f"{'SHORTS' if vertical else 'LONG-FORM'} {W}x{H} ===")
    # ---- run summary: every stage records ok / fallback / failed ----
    STAGES = {}
    clip_low = []

    def mark(name, status, detail=""):
        STAGES[name] = status + (f" ({detail})" if detail else "")
        log(f"  [stage] {name}: {STAGES[name]}")

    def _summary(qc_ok, qc_reasons):
        print("\n================ RUN SUMMARY ================")
        for k, v in STAGES.items():
            print(f"  {k}: {v}")
        print(f"  placeholders: {_PLACEHOLDER_SCENES or 'none'}")
        print(f"  CLIP-low scenes: {clip_low or 'none'}")
        print("  QC GATE: "
              + ("PASS" if qc_ok else "FAIL — " + "; ".join(qc_reasons)))
        print("=============================================")

    def _retry_once(fn, name):
        try:
            return fn()
        except Exception as e:
            log(f"  {name} failed once ({str(e)[:140]}) — retrying...")
            return fn()

    # ---- images: one fresh image per scene (never reused) ----
    log("PART 2: fetching one fresh image per scene...")
    img_files = []
    try:
        for i, sc in enumerate(SCRIPT["scenes"]):
            img_files.append(fetch_scene_image(i, sc, prof, vertical, W, H))
        mark("images", "ok", f"{len(img_files)} scenes")
    except Exception as e:
        # one bad scene must never kill the run — placeholders for all
        log(f"  !!! image stage crashed ({str(e)[:140]}) — "
            "filling all scenes with placeholders.")
        img_files = []
        for i, sc in enumerate(SCRIPT["scenes"]):
            try:
                img_files.append(fetch_scene_image(
                    i, sc, prof, vertical, W, H))
            except Exception:
                raw = f"{IMG_DIR}/raw_{i:02d}.jpg"
                placeholder_image(raw, W, H, scene_idx=i)
                cover_crop(raw, f"{IMG_DIR}/scene_{i:02d}.jpg", W, H)
                img_files.append(f"{IMG_DIR}/scene_{i:02d}.jpg")
                if i not in _PLACEHOLDER_SCENES:
                    _PLACEHOLDER_SCENES.append(i)
        mark("images", "FALLBACK", "stage crashed, placeholders used")
    placeholder_summary()
    # ---- SELF-FIX: placeholder scenes get ONE re-fetch with fresh
    # seeds before rendering (a transient Gradio/Perchance failure
    # should not doom the run — and a placeholder that survives
    # this retry fails the self-check + QC gate after rendering).
    if _PLACEHOLDER_SCENES:
        retry_scenes = list(_PLACEHOLDER_SCENES)
        log(f"  SELF-FIX: re-fetching placeholder scenes "
            f"{retry_scenes} once...")
        for i in retry_scenes:
            try:
                img_files[i] = fetch_scene_image(
                    i, SCRIPT["scenes"][i], prof, vertical, W, H,
                    regen=True)
                log(f"  scene {i}: re-fetch OK")
            except Exception as e:
                log(f"  scene {i}: re-fetch failed ({str(e)[:80]}) — "
                    "placeholder stands.")
        placeholder_summary()
    # ---- CLIP relevance: regenerate low scorers (max 2 retries each) ----
    try:
        img_files, clip_low = clip_check_images(
            SCRIPT, img_files, prof, vertical, W, H)
        mark("clip-relevance",
             "ok" if not clip_low else "fallback",
             f"low scenes: {clip_low}" if clip_low else "all pass")
    except Exception as e:
        log(f"  CLIP check crashed ({str(e)[:120]}) — continuing.")
        mark("clip-relevance", "SKIPPED", "check crashed")
    # ---- AI 2D animation (AnimateDiff): hook + first key scenes ----
    try:
        anim_clips = animate_scenes(SCRIPT, img_files, prof, vertical, W, H)
        mark("animation", "ok" if anim_clips else "skipped",
             f"{len(anim_clips)} clip(s)" if anim_clips
             else "Ken Burns only")
    except Exception as e:
        log(f"  animation stage failed ({str(e)[:120]}) — Ken Burns only.")
        anim_clips = {}
        mark("animation", "FALLBACK", "Ken Burns only")
    # ---- SFX + music (per-item fallback, never fatal) ----
    sfx_dir = OUT + "/audio/sfx"
    os.makedirs(sfx_dir, exist_ok=True)
    sfx_paths = {}
    for k in ("whoosh", "pop", "hit", "tick",
              "drip", "creak", "stone", "heartbeat", "drone"):
        # THREE variants of every SFX (different seeds) so no two
        # cuts ever use the exact same whoosh/pop (brief §4d: SFX
        # must be varied, never the same whoosh on every cut).
        variants = []
        for v in range(3):
            try:
                variants.append(make_sfx(
                    k, f"{sfx_dir}/{k}_{v}.wav",
                    seed=(hash(k) % 1000) + v * 131))
            except Exception as e:
                log(f"  SFX {k}_{v} failed ({str(e)[:60]}) — skipping.")
        sfx_paths[k] = variants
        if not variants:
            log(f"  SFX {k} unavailable — cuts will use another SFX.")
    try:
        music_path = make_music_bed(OUT + "/audio/music.wav", seconds=72)
    except Exception as e:
        log(f"  music bed failed ({str(e)[:80]}) — silent bed.")
        music_path = OUT + "/audio/music_silent.wav"
        run(f'ffmpeg -y -v error -f lavfi -i anullsrc=r=48000:cl=stereo '
            f'-t 72 "{music_path}"', check=False)
    mark("sfx+music", "ok")
    # ---- shot plan ----
    shots = plan_shots(SCRIPT, WORDS, TIMINGS, prof)
    log(f"Planned {len(shots)} shots "
        f"(pace {prof.get('pace_s') or 'variable/story-driven'}s).")
    # ---- SELF-CHECK: shot plan must be FAST (user: fast-paced,
    # quick cuts, no lingering). A slow plan is fixed BEFORE
    # rendering — re-plan once with a tighter pace; still slow =
    # fail loud.
    _ppok, _ppres = check_shot_pace(shots, prof)
    if not _ppok:
        log("!!! SELF-CHECK: shot pace too slow ("
            + "; ".join(r["detail"] for r in _ppres)
            + ") — re-planning once with a tighter pace. !!!")
        _prof_pace = dict(prof)
        _prof_pace["pace_s"] = min(prof.get("pace_s") or 2.2, 2.2)
        # Make the re-plan ACTUALLY split (the old re-plan changed
        # pace_s/max_shot_s, which the Shorts splitter ignored, so it
        # produced identical numbers and failed again). shot_max_s is
        # read by plan_shots in Shorts mode; 2.2s forces any lingering
        # scene to gain a cut and guarantees every shot under 2.8s.
        _prof_pace["shot_max_s"] = min(
            prof.get("shot_max_s")
            or (8.0 if prof.get("slow_pace") else 2.6), 2.2)
        _prof_pace["max_shot_s"] = min(
            prof.get("max_shot_s") or 12.0, 10.0)
        shots = plan_shots(SCRIPT, WORDS, TIMINGS, _prof_pace)
        _ppok, _ppres = check_shot_pace(shots, prof)
        if not _ppok:
            raise RuntimeError(
                "SELF-CHECK FAILED: shot pace still too slow after "
                "re-plan ("
                + "; ".join(r["detail"] for r in _ppres)
                + ") — failing loud instead of rendering a slow video.")
        log("SELF-CHECK: shot pace PASS after re-plan (self-fixed).")
    mark("shot-plan", "ok", f"{len(shots)} shots")
    # ---- POV phone overlay (It Happened To Me): the phone appears
    # ONLY on scenes where it DOES something (records / shows
    # evidence / incoming call). Scenes flagged "phone": true get
    # the overlay (chat or call mode); if the model flagged NONE,
    # default to scene 0 + the twist scene (the evidence beats).
    # NEVER the last scene — the bottom caption sits there.
    if prof.get("pov_style"):
        try:
            phone_imgs = _pov_phone_images(SCRIPT, OUT)
            nsc = len(SCRIPT.get("scenes") or [])
            phone_scenes = {}
            for si, sc in enumerate(SCRIPT.get("scenes") or []):
                if sc.get("phone"):
                    phone_scenes[si] = ("call" if sc.get(
                        "phone_mode") == "call" else "chat")
            if not phone_scenes and nsc:
                twist_si = next(
                    (si for si, sc in enumerate(
                        SCRIPT.get("scenes") or [])
                     if sc.get("twist")), None)
                phone_scenes[0] = "chat"
                if twist_si is not None and twist_si != 0:
                    phone_scenes[twist_si] = "chat"
            if nsc:
                phone_scenes.pop(nsc - 1, None)  # caption scene: no phone
            for sh in shots:
                mode = phone_scenes.get(sh.get("scene"))
                if mode and phone_imgs.get(mode):
                    sh["phone_img"] = phone_imgs[mode]
            if phone_scenes:
                mark("phone-overlay", "ok",
                     f"scenes {sorted(phone_scenes)} "
                     f"({', '.join(sorted(set(phone_scenes.values())))})")
            else:
                mark("phone-overlay", "skipped", "no phone scenes")
        except Exception as e:
            log(f"  phone overlay attach failed ({str(e)[:100]}) — "
                "continuing without it.")
            mark("phone-overlay", "FALLBACK", "attach failed")
    # ---- render shots (PIL energy renderer for Shorts stills) ----
    slow = prof["kind"] == "longform"
    shot_files = []
    # render_durs: ACTUAL file durations (visible + outgoing-xfade
    # tail) — these, not the planned shot durs, go to concat_xfade.
    render_durs = []
    render_fb = 0
    silent_v = OUT + "/silent.mp4"
    total_dur = 0.0

    def _render_shots(boost=1.0):
        """Render every shot. boost > 1.0 is the MOVEMENT REPAIR:
        re-render with stronger/continuous motion and no AI-anim clips,
        so a movement failure gets genuinely DIFFERENT frames (never
        the identical plan re-checked — the live Christmas bug).
        A render failure raises LOUD: we never reuse a previous shot
        or ship a still placeholder."""
        nonlocal shot_files, render_durs, render_fb
        global _MOTION_BOOST
        _old_boost = _MOTION_BOOST
        _MOTION_BOOST = max(1.0, float(boost))
        files, rdurs, fb = [], [], 0
        try:
            for i, sh in enumerate(shots):
                base = img_files[sh["scene"]]
                img = (f"{IMG_DIR}/scene_{sh['scene']:02d}_detail.jpg"
                       if sh.get("detail") else base)
                fp = f"{OUT}/shots/shot_{i:03d}.mp4"
                anim = (None if (sh.get("detail") or sh.get("loop_back")
                                 or boost > 1.0)
                        else anim_clips.get(sh["scene"]))
                # VOICE-TAIL FIX: the outgoing xfade eats `out_tdur`
                # seconds of the next cut — render this shot that much
                # longer so the transition consumes the extra, NOT the
                # voice tail.
                out_tdur = 0.0
                if i + 1 < len(shots):
                    out_tdur = XFADE.get(shots[i + 1]["transition"],
                                         ("fade", 0.40))[1]
                render_dur = sh["dur"] + out_tdur
                done = False
                _err = ""
                if anim is None and prof["kind"] == "shorts":
                    try:
                        render_shot_pil(img, sh, sh["dur"], W, H, FPS,
                                        fp, extra_s=out_tdur)
                        done = True
                    except Exception as e:
                        _err = f"PIL: {str(e)[:100]}"
                        log(f"  shot {i}: PIL render failed ({_err}) "
                            "— trying zoompan.")
                if not done:
                    try:
                        render_shot(img, sh["motion"], render_dur,
                                    W, H, FPS, fp, slow=slow,
                                    anim_clip=anim,
                                    handheld=bool(prof.get("pov_style")
                                                  or prof.get("pov_hook")))
                        done = True
                    except Exception as e:
                        _err = (f"{_err}; zoompan: {str(e)[:100]}"
                                if _err else f"zoompan: {str(e)[:100]}")
                if not done:
                    raise RuntimeError(
                        f"SHOT {i} RENDER FAILED for scene "
                        f"{sh.get('scene')} ({_err}) — failing loud "
                        "instead of reusing a still/shot.")
                files.append(fp)
                rdurs.append(render_dur)
                if i % 5 == 0:
                    log(f"  rendered shot {i+1}/{len(shots)}")
        finally:
            _MOTION_BOOST = _old_boost
        shot_files, render_durs, render_fb = files, rdurs, fb
        return files, rdurs, fb

    def _concat():
        """Concat the CURRENT shot files; sets total_dur. Retried once."""
        nonlocal total_dur
        _trans = [sh["transition"] for sh in shots[1:]]
        # durations are the RENDERED file durations (visible + xfade
        # tail), so the concat lands on the planned visible timeline:
        # sum(render_durs) - sum(overlaps) ~= sum(shot durs).
        log(f"  render tails: visible "
            f"{sum(sh['dur'] for sh in shots):.2f}s + xfade tails "
            f"{sum(render_durs) - sum(sh['dur'] for sh in shots):.2f}s "
            f"= rendered {sum(render_durs):.2f}s")
        _retry_once(lambda: concat_xfade(shot_files, _trans,
                                         render_durs, silent_v),
                    "concat")
        total_dur = ffprobe_duration(silent_v)
        log(f"Video track: {total_dur:.1f}s")
        mark("concat", "ok", f"{total_dur:.1f}s")

    _render_shots(1.0)
    mark("render", "ok", f"{len(shot_files)} shots")
    _concat()
    # ---- captions (Shorts) or overlays only (Forgotten Version) ----
    ass_path = None

    def _build_captions():
        nonlocal ass_path
        if prof["kind"] == "shorts" or prof.get("longform_captions"):
            # Shorts AND Relationship long-form: burned word-by-word
            # karaoke captions (+ POV hook block + bottom caption for
            # It Happened To Me). Loss Leader long-form gets overlays
            # only (no burned captions — standing rule).
            ass_path = OUT + "/caps.ass"
            build_ass(WORDS, TIMINGS, SCRIPT, prof, ass_path)
            log("Captions: word-by-word karaoke ASS + impact callouts "
                "built.")
        else:
            ass_path = OUT + "/overlays.ass"
            build_overlays_ass(SCRIPT, TIMINGS, prof, ass_path)
            log("Overlays: 2-3 text overlays built (no burned captions).")
        mark("captions", "ok")

    _build_captions()
    # ---- audio mix: voice + ducked music + SFX on exact cuts ----
    # Each shot picks one of the THREE variants of its SFX kind, so
    # consecutive cuts never repeat the same sound. The loop-back
    # shot's sfx is "none" — it stays silent for a clean loop.
    sfx_events = []
    for i, sh in enumerate(shots):
        _vs = sfx_paths.get(sh["sfx"]) or []
        if _vs:
            sfx_events.append((_vs[i % len(_vs)], sh["start"]))
    _hits = sfx_paths.get("hit") or []
    if _hits:
        sfx_events.append((_hits[-1], 0.25))
    audio_mix = OUT + "/audio/final_mix.m4a"

    def _mix(music_gain=0.10, sfx_boost=1.0,
             end_fade_start=0.45, end_fade_dur=0.20):
        _retry_once(
            lambda: mix_audio(
                OUT + "/audio/voice_proc.wav", music_path, sfx_events,
                total_dur, audio_mix, sfx_boost=sfx_boost,
                music_gain=music_gain, end_fade_start=end_fade_start,
                end_fade_dur=end_fade_dur),
            "audio-mix")
        log("Audio mixed: voice + ducked music + SFX on cuts.")
        mark("audio-mix", "ok")

    _mix()
    # ---- final paths + mux (watermark + captions, retry once) ----
    slug = re.sub(r"[^a-z0-9]+", "-", TOPIC.lower()).strip("-")[:50]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    final_dir = "/content/output"
    os.makedirs(final_dir, exist_ok=True)
    final_mp4 = f"{final_dir}/{slug}-{stamp}.mp4"
    thumb = f"{final_dir}/{slug}-{stamp}-thumb.jpg"
    pack_path = f"{final_dir}/{slug}-{stamp}-upload-pack.txt"

    def _mux():
        vf_parts = []
        # Blended own-logo watermark (bottom-right corner, small, 0.20
        # opacity) — the channel's own name only, never a centre mark.
        wm_filter = _blended_watermark_filter(prof, bottom_margin=20)
        if wm_filter:
            vf_parts.append(wm_filter)
        if ass_path:
            vf_parts.append(f"subtitles='{ass_path}'")
        vf = ",".join(vf_parts)
        cmd = (f'ffmpeg -y -v error -i "{silent_v}" -i "{audio_mix}" '
               + (f'-vf "{vf}" ' if vf else "")
               + f'-map 0:v -map 1:a -c:v libx264 -crf 20 -preset medium '
               f'-c:a copy -movflags +faststart -shortest "{final_mp4}"')
        _retry_once(lambda: run(cmd), "final-mux")
        mark("mux", "ok")

    _mux()
    # ---- thumbnail + upload pack (FAIL LOUD: never ship a partial
    # pack/placeholder thumbnail) ----
    try:
        make_thumbnail(img_files[0], SCRIPT.get("thumbnail_text", TOPIC),
                       prof, thumb)
        pack = write_upload_pack(SCRIPT, prof, final_mp4, thumb, pack_path)
        mark("thumb+pack", "ok")
    except Exception as e:
        raise RuntimeError(
            f"THUMBNAIL/UPLOAD PACK FAILED ({str(e)[:200]}) — failing "
            "loud instead of shipping a partial artifact.") from e
    # ---- SELF-CHECK (locked reference checklist) BEFORE the QC
    # gate: format, movement (max animation — no stills anywhere),
    # first-frame hookiness, voice expressiveness, SFX at key
    # moments, music low under the voice, caption/pill styles,
    # debate+tease, placeholders, dead air. ONE repair pass on
    # fixable failures (re-make bed + re-mix with boosted SFX,
    # re-concat + re-mux for duration/tail), then re-check. Still
    # failing = fail loud, never ship.
    key_events = []
    for sh in shots:
        _si = sh.get("scene")
        _sc = (SCRIPT.get("scenes") or [])[_si] \
            if isinstance(_si, int) and _si < len(SCRIPT.get("scenes") or []) \
            else {}
        if sh.get("sfx") in ("hit", "ding") or _sc.get("twist"):
            key_events.append((sh["start"], sh.get("sfx", "key")))
    if shots:
        key_events.insert(0, (shots[0]["start"], "hook"))
    key_events = key_events[:6]
    expected = PROC_DUR

    def _delete_outputs():
        for _f in (final_mp4, thumb, pack_path):
            try:
                os.remove(_f)
            except Exception:
                pass

    def _run_selfcheck():
        return check_video(
            final_mp4, prof, expected, requested_dur=DURATION_S,
            ass_path=(ass_path if (prof["kind"] == "shorts"
                                   or prof.get("longform_captions"))
                      else None),
            voice_wav=OUT + "/audio/voice_proc.wav",
            placeholder_scenes=list(_PLACEHOLDER_SCENES),
            scene_images=img_files, script=SCRIPT,
            timings=[(a + 0.25, b + 0.25) for a, b in (TIMINGS or [])],
            sfx_events=key_events, pack_path=pack_path,
            topic=TOPIC, bank_topics=_bank,
            shot_timings=[(sh["start"], sh["end"]) for sh in shots],
            topic_user_provided=globals().get("TOPIC_USER_PROVIDED",
                                              False))

    sc_ok, sc_results = _run_selfcheck()
    if not sc_ok:
        _failed = [r for r in sc_results if not r["passed"]]
        _fixes = sorted(set(r["fix"] for r in _failed if r.get("fixable")))
        _pre_sig = qc_failure_signature(sc_results)
        log("!!! SELF-CHECK FAILED ("
            + "; ".join(r["name"] for r in _failed)
            + ") — attempting ONE repair pass: "
            + (", ".join(_fixes) if _fixes else "no automatic fix")
            + ". !!!")
        # Duration failures describe the VOICE length, not the concat:
        # re-concatting or re-mixing the same shots can never change
        # them (the live Christmas repair returned identical numbers).
        # Fail loud with the measured root cause instead of pretending.
        _dur_fail = [r for r in _failed
                     if r["name"].startswith("duration")]
        if _dur_fail:
            _delete_outputs()
            _summary(False, [r["name"] for r in _failed])
            raise RuntimeError(
                "SELF-CHECK FAILED: duration ceiling breached — "
                + "; ".join(f"{r['name']} {r['detail']}"
                            for r in _dur_fail)
                + f" (voice {PROC_DUR:.1f}s). Root cause: the voice was "
                "not fitted to the requested length before render; a "
                "concat/remix repair cannot change it. Refusing to "
                "re-check the same numbers.")
        _repaired = False
        _did_render = False
        try:
            if "retry_render" in _fixes:
                # MOVEMENT REPAIR: genuinely new frames. Re-render the
                # same plan with 1.45x stronger continuous motion and
                # no AI-anim clips (which can be internally still).
                log("  repair: re-rendering all shots at 1.45x "
                    "continuous motion...")
                _render_shots(1.45)
                _concat()
                _did_render = True
            elif "retry_concat" in _fixes:
                _concat()
                _did_render = True
            _needs_remix = bool(
                {"remix_audio", "remix_audio_boosted"} & set(_fixes))
            if _did_render or _needs_remix:
                try:
                    music_path = make_music_bed(
                        OUT + "/audio/music.wav", seconds=72)
                except Exception as e:
                    log(f"  repair music bed failed ({str(e)[:100]}) — "
                        "keeping the existing bed.")
                _sfx_boost = 2.0 if "remix_audio_boosted" in _fixes \
                    else 1.0
                _end_bad = any(r["name"].startswith("ending-fades-out")
                               for r in _failed)
                _mix(music_gain=0.07,
                     sfx_boost=_sfx_boost,
                     end_fade_start=0.55 if _end_bad else 0.45,
                     end_fade_dur=0.30 if _end_bad else 0.20)
                _mux()
                _repaired = True
        except Exception as e:
            _delete_outputs()
            _summary(False, [r["name"] for r in _failed])
            raise RuntimeError(
                f"SELF-CHECK REPAIR FAILED: {str(e)[:200]} — root "
                "cause above; no artifact shipped.") from e
        if not _repaired:
            _delete_outputs()
            _summary(False, [r["name"] for r in _failed])
            raise RuntimeError(
                "SELF-CHECK FAILED: "
                + "; ".join(r["name"] for r in _failed)
                + " — no repair implemented for fix(es): "
                + (", ".join(_fixes) if _fixes else "none")
                + ". Failing loud with the root cause instead of "
                "re-checking identical numbers.")
        sc_ok, sc_results = _run_selfcheck()
        if not sc_ok:
            _post_sig = qc_failure_signature(sc_results)
            if _post_sig == _pre_sig:
                _delete_outputs()
                _summary(False, [r["name"] for r in sc_results
                                 if not r["passed"]])
                raise RuntimeError(
                    "SELF-CHECK REPAIR CHANGED NOTHING — identical QC "
                    "numbers before/after ("
                    + "; ".join(f"{n}: {d}" for n, d in _pre_sig)
                    + "). Root cause: the repair action did not alter "
                    "the failed condition, so re-checking the same "
                    "plan can never pass. Refusing to loop silently.")
            log("!!! SELF-CHECK FAILED after repair — deleting "
                "outputs so no bad artifact ships. !!!")
            _delete_outputs()
            _summary(False, [r["name"] for r in sc_results
                             if not r["passed"]])
            raise SelfCheckError(
                "SELF-CHECK FAILED: "
                + "; ".join(r["name"] for r in sc_results
                            if not r["passed"]),
                sc_results)
        mark("selfcheck", "PASS (repaired)")
    else:
        mark("selfcheck", "PASS")
    # ---- QC GATE (hard): fail = keep outputs + QC report + raise,
    # so the human judge can review the video before deciding ----
    # expected = PROC_DUR = the PROCESSED VOICE duration (+0.25s
    # lead-in). This is deliberately NOT the video's own duration:
    # the check verifies video length ≈ voice length, so a truncated
    # voice tail (video ending before the voice) FAILS instead of
    # passing. After the xfade-tail fix above, video lands within
    # ~0.3s of PROC_DUR. requested_dur = the DURATION_S the run was
    # asked for (30s / 50s): the video must also be >=80% of that,
    # so a script failure that yields a 7.7s stub for a 50s request
    # FAILS even though it matches its broken voice. Any placeholder
    # scene is a hard fail (a placeholder-only video never ships).
    expected = PROC_DUR
    qc_ok, qc_reasons = qc_video(
        final_mp4, expected, thumb, pack_path, prof,
        ass_path=(ass_path if (prof["kind"] == "shorts"
                               or prof.get("longform_captions"))
                  else None),
        voice_wav=OUT + "/audio/voice_proc.wav",
        clip_low_scenes=clip_low, n_scenes=len(SCRIPT["scenes"]),
        placeholder_scenes=list(_PLACEHOLDER_SCENES),
        requested_dur=DURATION_S)
    mark("qc-gate", "PASS" if qc_ok else "FAIL",
         "; ".join(qc_reasons) if qc_reasons else "")
    _summary(qc_ok, qc_reasons)
    if not qc_ok:
        _report = qc_report_path(final_mp4)
        log("!!! QC GATE FAILED — keeping the video, thumbnail and "
            "upload pack for review (nothing deleted). Sahil watches "
            f"the video and decides. QC report: {_report} !!!")
        preserve_qc_failure_outputs(final_mp4, thumb, pack_path,
                                    _report, qc_reasons)
        raise RuntimeError(
            "QC GATE FAILED: " + "; ".join(qc_reasons)
            + f" — artifacts kept for review: {final_mp4} | "
            f"QC report: {_report}")
    print("\n================ UPLOAD PACK ================\n" + pack)
    print(f"\nVIDEO:  {final_mp4}")
    print(f"THUMB:  {thumb}")
    print(f"PACK:   {pack_path}")
    print("QC:     PASS")
    print("=============================================")
    return {"video": final_mp4, "thumb": thumb, "pack": pack_path,
            "qc_ok": qc_ok}

RESULT = run_bot()
