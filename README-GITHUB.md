# 🤖 Muse Bot on GitHub Actions — FREE, automatic, you do nothing

This runs the Muse-Quality Bot **3 times a day, all by itself**, on
GitHub's free computers. No Colab, no "Run all", no waiting. The
finished video (MP4 + thumbnail + upload pack) appears in the
**Actions tab** — download it to your phone, then upload to YouTube
like always.

**What you get per run:** 1 Short (Loss Leader, 30s, topic researched
fresh by the bot itself — it asks Groq for new topics every run and
never repeats one; the built-in 64-topic bank is only a fallback),
same quality rules as the Colab bot — Groq script, Kokoro/Edge voice,
Perchance 3D images, word-by-word captions, SFX + music, thumbnail,
upload pack, QC.

**What you DON'T get on GitHub:** AnimateDiff (real 2D animation).
GitHub's free computers have **no GPU**, and AnimateDiff needs one.
Videos here are stills + Ken Burns motion (same as the Colab bot
before animation was added). For animated videos, run the Colab
notebook instead.

**Auto-upload to YouTube (OFF by default):** the workflow can also
upload the finished Short straight to YouTube — see
[YOUTUBE-AUTOUPLOAD-SETUP.md](YOUTUBE-AUTOUPLOAD-SETUP.md). It
stays off until you finish the one-time OAuth setup and set the
repo variable `YT_UPLOAD=true`. First uploads are Unlisted.

**Cost:** $0. Public repo = unlimited free minutes. (Private repo =
2,000 min/month free — one run is ~15-25 min, 3 runs/day is
~1,350-2,250 min/month, so public is the safe choice. The repo has
**no secrets in it** — your keys live in GitHub Secrets, not in the
files — so public is safe.)

---

## Setup — do once, from your phone browser (about 10 minutes)

### 1. Make a GitHub account (if you don't have one)
1. Open **github.com** in Chrome on your phone.
2. Tap **Sign up** → make a free account (email + password).
3. Done. (No card, no payment.)

### 2. Make a new repo (PUBLIC)
1. Tap the **+** (top right) → **New repository**.
2. Name: `muse-bot` (anything is fine).
3. Pick **Public** (important — unlimited free minutes).
4. Tap **Create repository**.
5. Leave this tab open — you'll come back here.

### 3. Upload the bot files
1. On your new repo page, tap **"uploading an existing file"**
   (or **Add file → Upload files**).
2. Upload **these files** from your phone (they're in
   `your_files/muse-quality-bot/` — download the folder to your
   phone first if needed, or upload from Google Drive):
   - `muse_bot.py`
   - `run_github.py`
   - `topics.json`
   - `requirements-github.txt`
   - `README-GITHUB.md` (this file, optional)
   - the `.github/workflows/bot.yml` file (inside the `.github`
     folder — **keep the folder structure**: it must be at
     `.github/workflows/bot.yml` in the repo, not at the top level)
   - the `src/` folder (optional — the source of the bot, for
     reference; the run only needs `muse_bot.py`)
3. Tap **Commit changes** (green button at the bottom).
4. Check the repo file list shows `run_github.py` and the
   `.github/workflows/bot.yml` file.

> Tip: uploading a whole folder from a phone is fiddly. Easiest way:
> on your phone, open the repo in Chrome → **Add file → Upload
> files** → pick the files one batch at a time. Do the
> `.github/workflows/bot.yml` file last, in its own upload, and
> GitHub will keep the `.github/workflows/` folders for it.

### 4. Add your two keys as Secrets (NEVER paste keys in chat or in a file)
1. Repo page → **Settings** (top bar) → left menu **Secrets and
   variables → Actions**.
2. Tap **New repository secret**.
3. Name: `GROQ_API_KEY` → paste your Groq key → **Add secret**.
4. Tap **New repository secret** again.
5. Name: `PIXABAY_API_KEY` → paste your Pixabay key → **Add secret**.
6. Done. The keys are now hidden — nobody (including anyone who
   views the public repo) can see them.

### 5. Test it once (manual run)
1. Repo page → **Actions** tab (top bar).
2. Left side → **"Muse Bot — Daily Shorts"** → tap **Run workflow**
   (right side) → **Run workflow** (green button).
3. Wait ~15-25 minutes. The run shows a yellow dot while working,
   green tick when done.
4. Tap the finished run → scroll down to **Artifacts** →
   **bot-output-1** → download. It has the MP4 + thumbnail +
   upload-pack TXT.
5. Watch the MP4. If it's good, upload it from YouTube Studio
   using the upload pack.

### 6. That's it — the schedule takes over
- The bot now runs **automatically at 09:00, 14:00 and 19:00 IST**
  every day (03:30 / 08:30 / 13:30 UTC).
- Each run picks a **fresh topic it hasn't used before** (the list
  is remembered between runs).
- You just open the **Actions tab** whenever you want, download the
  newest artifact, and upload the video.

---

## How to use it day to day

- **Get a video:** Actions tab → latest green run → Artifacts →
  download `bot-output-N` (ZIP with MP4 + thumbnail + upload pack).
- **Run one right now:** Actions tab → "Muse Bot — Daily Shorts" →
  Run workflow → pick a channel / type your own topic if you want →
  Run workflow.
- **Change the schedule:** edit `.github/workflows/bot.yml` → the
  `cron: "30 3,8,13 * * *"` line (times are UTC; IST = UTC + 5:30).
- **Change the channel:** the schedule always runs What IF Only.
  For Loss Leader or Forgotten Version, use **Run workflow** and pick
  the channel there.
- **Stop it:** Actions tab → the workflow → **⋯ → Disable workflow**.
  (Or delete the repo.)

## If a run fails (red X)

1. Tap the failed run → tap the failed step (red X) → read the last
   lines of the log.
2. Common causes:
   - **"GROQ_API_KEY is missing"** → the Secret isn't set (step 4
     above) or is spelled wrong. Secret names must be exactly
     `GROQ_API_KEY` / `PIXABAY_API_KEY`.
   - **Perchance / Edge TTS blocked** → normal on datacenter IPs;
     the bot falls back (Pixabay images, Kokoro/gTTS voice) and the
     run still finishes. Only worry if the video is all placeholders.
   - **Run timed out** → long-form (480s+) is too slow for GitHub
     CPU runners; keep DURATION_S at 30-45 (Shorts only).
3. After fixing, tap **Re-run jobs** on the failed run.

## Files in this folder

| File | What it is |
|---|---|
| `muse_bot.py` | The whole bot (script + voice + images + edit). Same file the Colab notebook uses. Never edit by hand — it is regenerated from `src/`. |
| `run_github.py` | GitHub runner: reads config from env, auto-picks a topic, patches the two Colab paths (`/content/...` → local folders), runs the bot. Has a `--self-test` mode. |
| `topics.json` | Topic bank (24 What IF Only / 22 Loss Leader / 18 Forgotten Version) — fallback only; the bot researches fresh topics first. |
| `used_topics.json` | Created on first run; remembers used topics (persisted by the workflow cache). Do NOT upload this by hand. |
| `requirements-github.txt` | Python packages the workflow installs. |
| `.github/workflows/bot.yml` | The schedule + run steps. |
| `src/` | Bot source in 3 parts (for reference / regen). |

## Limits (honest)

- **No GPU → no AnimateDiff.** Ken Burns stills motion only.
- **No MAI_03 / Chip / vdc_5723 voices.** Same as the Colab bot:
  Edge TTS → Kokoro → gTTS.
- **Perchance can be blocked** from GitHub IPs (Cloudflare). The
  bot falls back to Pixabay stock, then Pollinations, then a
  placeholder — the run never dies for images, but check the video
  before uploading.
- **~15-25 min per Short.** Long-form is too slow here — use Colab.
- **Artifacts expire after 30 days.** Download videos you want to
  keep; don't leave them in the Actions tab.
