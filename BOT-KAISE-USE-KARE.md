# BOT KHUD KAISE USE KARE — Sahil ke steps

Bot: GitHub Actions pe chalta hai. Na PC chahiye, na Colab, na Claude Code. Sirf phone + GitHub app/browser.

## 1. RUN TRIGGER KARNA (video banwana)
1. Phone pe GitHub app kholo (ya browser me github.com).
2. Repo kholo: **uasahil324-bit/muse-bot**
3. Upar **Actions** tab pe tap karo.
4. Left side me **"Muse Bot — Daily Shorts"** workflow pe tap karo.
5. Right side **"Run workflow"** button (green) pe tap karo.
6. Ye bharo:
   - **channel:** chat-stories (Group Chat TV) / loss-leader / relationship-stories / what-if-only / the-forgotten-version / all
   - **duration:** 30
   - **long_form:** 0
   - **chat_format:** phone (default) ya grid
   - **topic:** khaali chhodo = bot khud topic sochega; ya apna topic likh do
7. **"Run workflow"** (green) pe tap karo. Run shuru!

## 2. RUN CHECK KARNA
1. Actions page pe run dikhega — pehle yellow (chal raha), phir green tick (ho gaya) ya red X (fail).
2. Ek video ko ~8-10 min lagte hain.
3. Run pe tap karke andar 3 jobs dikhenge: Plan matrix, Make one video, Merge used-topics history. Teeno green = success.

## 3. VIDEO DOWNLOAD KARNA
1. Run ke page pe neeche scroll karo — **Artifacts** section.
2. **bot-output-<number>-<channel>-slot1** (zip file) pe tap karo — download ho jayega.
3. Phone pe unzip karo (Files app ya ZArchiver se).
4. Andar 3 cheezein milengi:
   - **.mp4** — video
   - **-thumb.jpg** — thumbnail
   - **-upload-pack.txt** — title, description, hashtags, settings

## 4. YOUTUBE PE UPLOAD KARNA
1. YouTube Studio app kholo → Create → Shorts → MP4 select karo.
2. Upload-pack TXT se **title + description + hashtags** copy-paste karo.
3. **Thumbnail** me -thumb.jpg select karo (custom thumbnail).
4. Settings: Short, **Not made for kids**, Language **English**, Category **Entertainment**, Licence **Standard**, Comments **On**.
5. Publish/Schedule karo. Verify karo: video **Content → Shorts** me dikhe, Videos tab me nahi.

## 5. DAILY AUTOMATIC SCHEDULE (kuch karna nahi)
- Bot roz subah **05:00 UTC (10:30 IST)** khud chalta hai.
- 9 Shorts banta hai (3 channels × 3 slots) — ~05:15 UTC (10:45 IST) tak artifacts ready.
- Bas Actions page pe jaake artifacts download karo aur upload karo.

## 6. AGAR RUN FAIL HO (red X)
1. Ghabrana nahi — run number mujhe bhej do (Actions page pe dikhta hai).
2. Main log dekh ke fix karunga aur dobara run karunga.
3. Fail hone ka matlab: video kharab nahi bani — bot ne khud rok di (QC fail), kharab video kabhi ship nahi hoti.

## YAAD RAKHNE WALI BAATEIN
- Bot ko Google/YouTube login nahi chahiye — tum khud upload karte ho, wahi rule hai.
- Topic khaali chhodo to bot khud breakout topic sochega.
- Ek run = ek video. 3 videos chahiye to 3 baar run karo (ya channel=all se 9 ek saath).
- Video quality kharab lage to mujhe batao — main fix karunga, tumhe kuch nahi karna.
