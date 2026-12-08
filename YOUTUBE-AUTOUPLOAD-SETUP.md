# 📤 YouTube Auto-Upload — Setup Guide (do once, ~20 min, phone se)

**What it does:** after the bot finishes a Short, the workflow
uploads it straight to YouTube — title, description, hashtags and
category come from the bot's upload pack. You do nothing per video.

**It is OFF by default.** Nothing uploads until you finish ALL the
steps below AND set `YT_UPLOAD=true`. The video + thumbnail + upload
pack are always saved as an artifact first, so even if an upload
fails, nothing is lost.

**First uploads are UNLISTED on purpose.** Check the first video in
YouTube Studio, and only then let future runs go Public.

---

## What you need

- The Google account that owns the YouTube channel (Loss Leader /
  the new chat-stories channel). The upload goes to whichever
  channel that account owns — use the right account.
- A phone browser (Chrome). No PC needed. No payment anywhere.

---

## Step 1 — Google Cloud project banao (5 min)

1. Chrome me kholo: **console.cloud.google.com**
2. Sign in with the channel's Google account.
3. Upar **project dropdown** (likha hoga "Select a project") →
   **New Project** → Name: `muse-bot` → **Create**.
4. Wait ~30 sec — project ban jayega.

## Step 2 — YouTube Data API v3 ON karo (2 min)

1. Same page pe left menu → **APIs & Services → Library**.
2. Search karo: `YouTube Data API v3` → uspe tap karo → **Enable**.
3. Done. (Isse upload ka permission milta hai.)

## Step 3 — OAuth consent screen (3 min)

1. Left menu → **APIs & Services → OAuth consent screen**.
2. **User Type: External** chuno → **Create**.
3. App name likho: `Muse Bot` → User support email: apni email chuno
   → Developer contact: apni email → **Save and Continue**.
4. **Scopes** page → **Save and Continue** (kuch add mat karo).
5. **Test users** page → **Add Users** → apni email (channel wali)
   add karo → **Save and Continue**.
6. Done. App abhi **Testing** mode me hai — ye normal hai.

> ⚠️ **Testing mode ka ek rule yaad rakho:** Testing-mode apps ke
> refresh token **7 din me expire** ho jate hain. Iska matlab har
> 7 din baad Step 5 dobara karna padega — UNLESS tum app ko
> "Publish" kar do (neeche "7-day expiry" section dekho).

## Step 4 — OAuth client banao (2 min)

1. Left menu → **APIs & Services → Credentials**.
2. Upar **+ Create Credentials → OAuth client ID**.
3. Application type: **Desktop app** chuno → Name: `muse-bot` →
   **Create**.
4. Ek popup me **Client ID** aur **Client secret** dikhenge.
   Dono ko **copy karke kahi safe likh lo** (Notes app me).
   Ye `YT_CLIENT_ID` aur `YT_CLIENT_SECRET` hain.

## Step 5 — Refresh token lo (OAuth Playground, 5 min)

Ye sabse easy tareeka hai — koi code nahi chalana.

1. Chrome me kholo: **developers.google.com/oauthplayground**
2. Upar right **gear/settings icon** (⚙️) dabao →
   **"Use your own OAuth credentials"** pe tick karo →
   Step 4 wala **Client ID** aur **Client secret** paste karo →
   **Close**.
3. Left side list me **"YouTube Data API v3"** kholo →
   **`https://www.googleapis.com/auth/youtube.upload`** pe tick
   karo → **"Authorize APIs"** dabao.
4. Google sign-in: **channel wala account** chuno.
5. **"Google hasn't verified this app"** warning aayega — ye normal
   hai (tumhara apna app hai, Google ne verify nahi kiya).
   **Advanced** dabao → **"Go to Muse Bot (unsafe)"** → **Allow**.
6. Wapas Playground pe aoge → **"Exchange authorization code
   for tokens"** dabao.
7. **Refresh token** dikhega — **copy karo**. Ye
   `YT_REFRESH_TOKEN` hai. (Access token ko ignore karo — woh
   1 ghante me expire hota hai, refresh token hi kaam ka hai.)

> 🔒 **Keys kabhi chat ya file me mat bhejo.** Sirf GitHub
> Secrets me daalo (Step 6).

## Step 6 — 3 Secrets GitHub pe add karo (2 min)

Repo: **uasahil324-bit/muse-bot** → **Settings** →
**Secrets and variables → Actions** → **New repository secret**:

| Name | Value |
|---|---|
| `YT_CLIENT_ID` | Step 4 wala Client ID |
| `YT_CLIENT_SECRET` | Step 4 wala Client secret |
| `YT_REFRESH_TOKEN` | Step 5 wala refresh token |

Har ek ke liye: Name likho → value paste karo → **Add secret**.

## Step 7 — Auto-upload ON karo

Repo → **Settings** → **Secrets and variables → Actions** →
upar **Variables** tab → **New variable**:
- Name: `YT_UPLOAD` → Value: `true` → **Add variable**.

Optional: privacy ke liye ek aur variable:
- Name: `YT_PRIVACY` → Value: `public` (default `unlisted` hai —
  pehle video ke baad hi `public` karo, neeche dekho).

## Step 8 — Test karo (pehli baar, UNLISTED)

1. Repo → **Actions** tab → **"Muse Bot — Daily Shorts"** →
   **Run workflow** → channel **loss-leader** → **Run workflow**.
2. **15–25 min wait** karo → green tick aayega.
3. Run ke log me dikhega: `UPLOADED: https://www.youtube.com/watch?v=...`
4. YouTube Studio kholo → video **Unlisted** me hogi → **poori
   video dekho** (title, description, thumbnail, captions).
5. Sab sahi lage to: video ko **Public** kar do (Studio me), aur
   future runs ke liye Step 7 wala `YT_PRIVACY` variable `public`
   kar do.

**Agar pehli video kharab lage to:** `YT_UPLOAD` ko `false` kar
do (Step 9) — bot wapas sirf artifacts banayega, tum khud upload
karoge. Kuch nahi toota.

## Step 9 — Band kaise karo (kabhi bhi)

Repo → **Settings** → **Secrets and variables → Actions** →
**Variables** tab → `YT_UPLOAD` → **Edit → `false`** (ya delete
kar do). Bas — upload step skip ho jayega, video artifact me
aati rahegi. Wapas ON karne ke liye `true` kar do.

---

## 7-day expiry (Testing mode) — 2 options

**Option A — Har 7 din refresh token dobara banao (2 min):**
Step 5 dobara karo, naya refresh token Secret me update karo.
Kaam chal jayega, bas haftawar yaad rakhna hai.

**Option B — App ko Publish kar do (ek baar, recommended):**
Cloud Console → **APIs & Services → OAuth consent screen** →
**Publish App** dabao. App "In production" ho jayega aur refresh
token 7 din me expire **nahi** hoga.
- Consent karte waqt "unverified app" warning dikhega — ye sirf
  warning hai, tumhare apne account ke liye upload kaam karega.
- Google verification (jo warning hatata hai) sirf tab chahiye
  jab 100 se zyada log tumhara app use karein — yahan sirf tum
  ho, isliye zaroori nahi.
- Note: Google kabhi bhi sensitive scopes wale app ke liye
  verification maang sakta hai. Agar aisa hua, Option A pe wapas
  jao (har 7 din token renew).

---

## Quota (paisa / limit)

- **Free hai.** Default quota: **10,000 units/day**.
- Ek upload ≈ **1,600 units**. 3 Shorts/day ≈ 4,800 units —
  aaram se fit hota hai.
- Quota **raat 12 baje Pacific Time** reset hota hai.
- Agar kabhi "quotaExceeded" error aaye: us din aur upload mat
  karo, kal khud theek ho jayega. (Quota increase Cloud Console
  se request kar sakte ho, par 3/day ke liye zaroorat nahi.)

## Agar upload fail ho (kya karna hai)

| Log me kya dikhega | Matlab | Fix |
|---|---|---|
| `bad or expired refresh token (401)` | Token expire / galat hai | Step 5 dobara karo, Secret update karo |
| `quotaExceeded (403)` | Aaj ki quota khatam | Kal wait karo |
| `lacks the youtube.upload scope (403)` | Galat scope se authorize kiya | Step 5 me wahi scope tick karo jo upar likha hai |
| `YouTube Data API v3 is not enabled (403)` | API ON nahi hai | Step 2 dobara karo |
| `AUTO-UPLOAD FAILED` | Koi bhi upload error | Video artifact me safe hai — Actions tab se download karke manually upload karo |

**Yaad rakho:** upload fail hone par bhi run **green** rehta hai
aur video artifact me milti hai. Kuch lose nahi hota.

## Security notes

- Refresh token = tumhare YouTube account ki chabi. Sirf GitHub
  Secrets me rakho — kabhi chat, file, ya repo me mat daalo.
- Access band karna ho to: Google Account → **Security →
  Third-party access** → "Muse Bot" → **Remove Access**. Ya
  GitHub Secrets delete kar do.
- Upload sirf us channel pe jayega jo OAuth karte waqt chuna tha.
  Dusre channel pe upload karna ho to us channel wale account se
  Step 5 dobara karo.
