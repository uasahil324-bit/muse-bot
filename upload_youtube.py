#!/usr/bin/env python3
"""Upload a finished bot video to YouTube via the Data API v3.

Standalone — it does NOT touch the bot. The GitHub workflow runs it
AFTER the artifact upload, only when the repo variable YT_UPLOAD is
"true" and the three YT_* secrets exist. If it fails (or is off),
the video + thumbnail + upload pack are still saved as artifacts.

AUTH: OAuth 2.0 refresh token (NOT an API key — uploads need a user
account). Credentials come ONLY from environment variables:
    YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
They are NEVER written to any file. See YOUTUBE-AUTOUPLOAD-SETUP.md
for how Sahil creates them (one-time, in his own browser).

WHAT IT UPLOADS
---------------
* Video file: --video, or the newest .mp4 in ./output/
* Metadata: --pack, or the newest *-upload-pack.txt in ./output/
  (TITLE / DESCRIPTION / HASHTAGS / CATEGORY lines written by the
  bot's write_upload_pack). CLI flags override the pack.
* Thumbnail: --thumb, or the .jpg next to the video (best effort,
  non-fatal — a failed thumbnail never fails the upload).
* Privacy: --privacy unlisted (default, SAFE) or public.

USAGE
-----
    python3 upload_youtube.py --dry-run
    python3 upload_youtube.py --privacy unlisted
    python3 upload_youtube.py --video output/x.mp4 --pack output/x-upload-pack.txt

EXIT CODES: 0 = uploaded (or dry-run OK) / skipped-no-video,
            2 = usage/config error, 3 = auth error (bad/expired token),
            4 = quota exceeded, 5 = other YouTube API error.

QUOTA: one upload costs ~1,600 of the 10,000 units/day default
quota, so 3 Shorts/day (~4,800 units) fits comfortably.
"""
import argparse
import glob
import json
import os
import re
import sys
import time

YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
CATEGORY_IDS = {"entertainment": "24", "education": "27"}
TOKEN_URI = "https://oauth2.googleapis.com/token"


def log(msg):
    print(f"[upload] {msg}", flush=True)


def newest(pattern):
    """Newest file matching glob pattern, or ''."""
    files = sorted(glob.glob(pattern), key=os.path.getmtime)
    return files[-1] if files else ""


def parse_pack(path):
    """Parse the bot's upload-pack .txt into metadata.

    Format (written by write_upload_pack in src/bot_part3.py):
        TITLE: <title>
        DESCRIPTION:
        <multi-line description>
        HASHTAGS: a, b, c
        CATEGORY: Entertainment
    """
    text = open(path, encoding="utf-8").read()
    meta = {"title": "", "description": "", "tags": [], "category": ""}
    m = re.search(r"^TITLE:\s*(.+)$", text, re.M)
    if m:
        meta["title"] = m.group(1).strip()
    m = re.search(r"^DESCRIPTION:\n(.*?)\nHASHTAGS:", text, re.S | re.M)
    if m:
        meta["description"] = m.group(1).strip()
    m = re.search(r"^HASHTAGS:\s*(.+)$", text, re.M)
    if m:
        meta["tags"] = [t.strip().lstrip("#") for t in
                        m.group(1).split(",") if t.strip()]
    m = re.search(r"^CATEGORY:\s*(.+)$", text, re.M)
    if m:
        meta["category"] = m.group(1).strip()
    return meta


def clean_tags(tags):
    """YouTube tags: no '#', each <= 30 chars, total <= 500 chars."""
    out = []
    total = 0
    for t in tags:
        t = t.strip().lstrip("#").strip()
        if not t:
            continue
        t = t[:30]
        if total + len(t) + 1 > 500:
            break
        out.append(t)
        total += len(t) + 1
    return out


def build_body(meta, privacy):
    """Metadata dict for videos.insert, with YouTube limits applied."""
    title = (meta["title"] or "Untitled Short")[:100]
    if len(meta["title"] or "") > 100:
        log("WARNING: title truncated to 100 chars (YouTube limit)")
    desc = (meta["description"] or "")[:5000]
    if len(meta["description"] or "") > 5000:
        log("WARNING: description truncated to 5000 chars (YouTube limit)")
    cat = CATEGORY_IDS.get((meta["category"] or "").lower(), "27")
    return {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": clean_tags(meta["tags"]),
            "categoryId": cat,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }


def upload(video_path, body, thumb_path):
    """Real upload. Imports google libs lazily so --dry-run and
    config errors work without them installed."""
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        log("ERROR: google-api-python-client / google-auth-oauthlib "
            "not installed.")
        log("Install: pip install google-api-python-client "
            "google-auth-oauthlib")
        return 2, None

    client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    refresh = os.environ.get("YT_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh):
        log("ERROR: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN "
            "must all be set (GitHub Secrets — never in a file).")
        return 2, None

    creds = Credentials(
        None, refresh_token=refresh, token_uri=TOKEN_URI,
        client_id=client_id, client_secret=client_secret,
        scopes=[YOUTUBE_UPLOAD_SCOPE])
    try:
        yt = build("youtube", "v3", credentials=creds)
    except Exception as e:  # bad client id/secret etc.
        log(f"ERROR: could not build YouTube client: {e}")
        return 3, None

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=media)
    log(f"Uploading {os.path.basename(video_path)} "
        f"({os.path.getsize(video_path) / 1e6:.1f} MB) ...")
    try:
        resp = None
        tries = 0
        while resp is None:
            try:
                _, resp = req.next_chunk()
            except HttpError as e:
                if e.resp.status in (500, 502, 503, 504) and tries < 5:
                    tries += 1
                    wait = 2 ** tries
                    log(f"Transient YouTube error ({e.resp.status}), "
                        f"retry {tries}/5 in {wait}s ...")
                    time.sleep(wait)
                    continue
                raise
    except Exception as e:
        return classify_error(e), None

    video_id = resp.get("id", "")
    if not video_id:
        log(f"ERROR: upload finished but no video id came back: {resp}")
        return 5, None
    url = f"https://www.youtube.com/watch?v={video_id}"
    log(f"UPLOADED: {url}")
    log(f"SHORTS URL: https://www.youtube.com/shorts/{video_id}")

    # Thumbnail: best effort, never fatal.
    if thumb_path and os.path.exists(thumb_path):
        try:
            yt.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb_path,
                                           mimetype="image/jpeg")
            ).execute()
            log("Thumbnail set.")
        except Exception as e:
            log(f"NOTE: thumbnail could not be set ({e}) — "
                "video is still live; set it in YouTube Studio.")
    return 0, video_id


def classify_error(e):
    """Map a YouTube API error to a clear message + exit code."""
    from googleapiclient.errors import HttpError
    msg = str(e)
    if isinstance(e, HttpError):
        try:
            detail = json.loads(e.content.decode() or "{}")
            errs = detail.get("error", {}).get("errors", [{}])
            reason = errs[0].get("reason", "")
            message = errs[0].get("message", msg)
        except Exception:
            reason, message = "", msg
        status = e.resp.status
        if status in (401,):
            log("ERROR: bad or expired refresh token (401).")
            log("Re-generate YT_REFRESH_TOKEN — see "
                "YOUTUBE-AUTOUPLOAD-SETUP.md step 4 (tokens from a "
                "Testing-mode app expire after 7 days; publish the "
                "app or re-generate).")
            return 3
        if status == 403 and reason == "quotaExceeded":
            log("ERROR: YouTube API quota exceeded for today (403).")
            log("Default quota is 10,000 units/day; one upload is "
                "~1,600. Wait until tomorrow (quota resets at "
                "midnight Pacific) or request a quota increase in "
                "Google Cloud Console.")
            return 4
        if status == 403 and reason in ("forbidden",
                                        "insufficientPermissions"):
            log("ERROR: the OAuth token lacks the youtube.upload "
                "scope (403).")
            log("Re-authorize with the scope "
                "https://www.googleapis.com/auth/youtube.upload "
                "and save the NEW refresh token as a GitHub Secret.")
            return 3
        if status == 403 and "not enabled" in message:
            log("ERROR: YouTube Data API v3 is not enabled on the "
                "Google Cloud project (403). Enable it: Cloud "
                "Console -> APIs & Services -> Library -> "
                "YouTube Data API v3 -> Enable.")
            return 2
        if status == 400:
            log(f"ERROR: YouTube rejected the upload (400): {message}")
            return 5
        log(f"ERROR: YouTube API error {status}: {message}")
        return 5
    if "duplicate" in msg.lower():
        log("ERROR: YouTube flagged this as a duplicate upload.")
        return 5
    log(f"ERROR: upload failed: {e}")
    return 5


def main():
    ap = argparse.ArgumentParser(
        description="Upload a bot video to YouTube (Data API v3).")
    ap.add_argument("--video", default="",
                    help="MP4 to upload (default: newest .mp4 in output/)")
    ap.add_argument("--pack", default="",
                    help="Upload-pack .txt (default: newest in output/)")
    ap.add_argument("--thumb", default="",
                    help="Thumbnail JPG (default: .jpg next to the video)")
    ap.add_argument("--title", default="", help="Override pack title")
    ap.add_argument("--description", default="",
                    help="Override pack description")
    ap.add_argument("--tags", default="",
                    help="Override pack tags (comma-separated)")
    ap.add_argument("--category", default="",
                    help="Override pack category (Entertainment/Education)")
    ap.add_argument("--privacy", default="unlisted",
                    choices=["unlisted", "public", "private"],
                    help="Privacy (default: unlisted — safe)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print what WOULD be uploaded, do nothing")
    args = ap.parse_args()

    video = args.video or newest("output/*.mp4") or newest("*.mp4")
    if not video or not os.path.exists(video):
        log("SKIP: no video file found (bot probably failed to render). "
            "Nothing to upload — the run still succeeds, artifact "
            "already saved.")
        return 0
    pack = args.pack or newest("output/*-upload-pack.txt")
    meta = parse_pack(pack) if pack and os.path.exists(pack) else {}
    if not pack:
        log("NOTE: no upload-pack found — using CLI args / defaults.")
    if args.title:
        meta["title"] = args.title
    if args.description:
        meta["description"] = args.description
    if args.tags:
        meta["tags"] = [t.strip() for t in args.tags.split(",")]
    if args.category:
        meta["category"] = args.category
    thumb = args.thumb
    if not thumb:
        base = os.path.splitext(video)[0]
        for cand in (base + ".jpg", base + "-thumbnail.jpg",
                     newest("output/*-thumbnail*.jpg")):
            if cand and os.path.exists(cand):
                thumb = cand
                break

    body = build_body(meta, args.privacy)
    log(f"Video:    {video} "
        f"({os.path.getsize(video) / 1e6:.1f} MB)")
    log(f"Title:    {body['snippet']['title']}")
    log(f"Category: {body['snippet']['categoryId']} "
        f"({meta.get('category') or 'default Education'})")
    log(f"Tags:     {', '.join(body['snippet']['tags'][:8])}"
        + (" ..." if len(body['snippet']['tags']) > 8 else ""))
    log(f"Privacy:  {args.privacy}")
    log(f"Thumb:    {thumb or '(none)'}")
    desc_preview = body["snippet"]["description"][:200].replace("\n", " ")
    log(f"Desc:     {desc_preview}"
        + (" ..." if len(body["snippet"]["description"]) > 200 else ""))
    if args.dry_run:
        log("DRY-RUN: nothing uploaded.")
        return 0

    code, video_id = upload(video, body, thumb)
    if code == 0 and video_id:
        result_path = os.path.join(os.path.dirname(video) or ".",
                                   "youtube-upload-result.txt")
        try:
            with open(result_path, "w") as f:
                f.write(f"VIDEO_ID: {video_id}\n"
                        f"URL: https://www.youtube.com/watch?v={video_id}\n"
                        f"SHORTS: https://www.youtube.com/shorts/{video_id}\n"
                        f"PRIVACY: {args.privacy}\n")
            log(f"Result written: {result_path}")
        except Exception:
            pass
    return code


if __name__ == "__main__":
    sys.exit(main())
