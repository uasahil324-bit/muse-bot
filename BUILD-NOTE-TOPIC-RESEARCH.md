# Build note — Self-researching topics (Dec 8, 2026)

The bot now researches fresh topics itself every run (Groq) instead of
only picking from the fixed 64-topic bank. Topics never repeat — the
bank is only a fallback.

## What was added

**`src/bot_part1.py`** (Groq lives here, so the research lives here):
- `research_topic(channel, used_topics, n=10)` — calls Groq (same
  model/key as script gen, `openai/gpt-oss-120b`) with a short
  per-channel niche prompt + the used-topics list, asks for 10 fresh
  topics as JSON `{"topics": [...]}`. Never raises — any failure logs
  and returns `[]`.
- `TOPIC_RESEARCH` — per-channel niche prompts:
  - What IF Only: "Your Life as [famous character / everyday object]",
    popular characters/objects only, absurd everyday problems, broad appeal.
  - Loss Leader: dead retailers, how boring companies make money,
    one-decision blunders, B2B economics; factual; NEVER Apple/Tesla/
    Netflix, Quibi, Bre-X.
  - Forgotten Version: "[famous creature] was never what you think";
    NEVER Fairies, Jinn, Baba Yaga.
- `_topic_key()` / `_topic_is_duplicate()` — fuzzy duplicate check:
  content words (stopwords removed, light stemming for plurals),
  duplicate if Jaccard overlap >= 0.5 or one topic's words are a
  subset of the other's (catches rephrases like "How Spotify pays
  its artists" vs "How Spotify pays artists", and "Costco hot dog"
  vs "Costco hot dog $1.50"). Different topics about the same
  character are NOT duplicates (e.g. two different Batman topics).
- `TOPIC_BANK` — the same 64 topics as `topics.json`, embedded in the
  bot so it is self-contained (the Colab notebook has no topics.json).
- `pick_topic_auto(channel)` — research first (random pick from the
  filtered survivors), then unused bank topic, then reuse the OLDEST
  used topic if the bank is exhausted (logged clearly). Never raises.
- Used-topic tracking: the picked topic is written to
  `used_topics.json` immediately (Colab: `/content/used_topics.json`;
  GitHub: `./used_topics.json`, persisted by the workflow cache).
  User-supplied topics are recorded too, so research avoids them later.
- `__RUN_PART1__` wiring: empty TOPIC → `pick_topic_auto()`; a typed
  topic is used as-is and recorded.

**Colab:**
- `build_single.py` — the RUN-cell preamble no longer has the fixed
  `_TOPIC_BANK` / `_pick_topic`; it passes TOPIC through and the bot
  picks. Intro updated. `muse-bot-single.ipynb` rebuilt (112 KB) and
  uploaded to Drive IN PLACE, same file ID
  `1DcUNNarJbIEpLwT_R5e-DG8kBX4O06Rm` — Drive size 115,409 bytes =
  local size exactly, same link as before.
- `build_notebook.py` — CONFIG default is now `TOPIC = ""`
  (auto-research); intro bullet added. `muse-quality-bot.ipynb`
  rebuilt (116 KB).

**GitHub:**
- `run_github.py` — no longer picks from the bank; passes TOPIC
  through (empty = bot researches). Reads the final TOPIC back from
  the bot namespace for the run summary. `pick_topic()` removed;
  self-test now checks the bank match + research functions exist.
  No workflow change needed (it already calls `run_github.py`).
- `README-GITHUB.md` — one line added (topics researched fresh,
  bank is fallback) + topics.json table row updated.
- `topics.json` — kept as the fallback bank (not deleted).

## How research works (per run)

1. Bot loads `used_topics.json` for the channel.
2. Groq gets the niche prompt + up to 60 used topics, returns 10
   candidates as JSON (one extra Groq call, ~1,500 max tokens).
3. Candidates are fuzzy-filtered against used topics; one survivor
   is picked at random and recorded immediately.
4. If Groq fails, or all candidates are duplicates → unused bank
   topic. If the bank is exhausted → oldest used topic, logged.
5. The run NEVER dies because topic research failed.

## Example topics (illustrative — the KIND of topics the research
## prompt asks Groq for; actual outputs vary per run)

- What IF Only: "Your Life as a WiFi Router during a power cut",
  "Thanos tries to return the Infinity Stones without a receipt",
  "Your Life as a Fridge Light", "Darth Vader at a parent-teacher
  meeting", "Your Life as an Elevator that stops on every floor".
- Loss Leader: "How a laundromat makes money", "Why movie popcorn
  costs more than the ticket", "How a car wash makes money",
  "Why gyms sell pizza", "How a parking garage prints money".
- Forgotten Version: "The Sphinx was never a riddle — she was a
  warning", "Chimera was never one monster — it was three",
  "The Phoenix was never reborn — it was replaced".

## Verification (no live run — no keys)

- `py_compile` passes on all 8 files (3 parts, muse_bot.py,
  run_github.py, both builders, regen script).
- Simulation test (`/tmp/test_topic_research.py`): **13/13 PASS** —
  fresh pick from mixed candidates, markdown-wrapped JSON parses,
  Groq failure → bank fallback, only-duplicates → bank fallback,
  bank exhausted → oldest reused, duplicate-detector unit checks
  (exact repeat, rephrase, subset = dup; different Batman/Hulk
  topics = not dup), record/load roundtrip.
- `run_github.py --self-test`: **9/9 PASS** (patches, compile, bank
  loads, built-in bank matches topics.json, research functions
  defined, AnimateDiff gate False, missing-key guard exit 2).
- Both notebooks verified to contain `research_topic` /
  `pick_topic_auto` and NOT the old preamble `_TOPIC_BANK`.
- `used_topics.json` was not polluted by testing (clean, as before).

## What Sahil needs to do

- **Colab:** reload the notebook tab (same Drive link). If "Review
  remote changes" appears: tap **Cancel**, never "Save your changes",
  then reload. Next "Run all" researches a fresh topic by itself.
- **GitHub:** nothing — the next scheduled/manual run researches a
  fresh topic automatically (files are already in the repo folder;
  upload them per README-GITHUB.md if not done yet).
- **First proof:** watch the run log — it prints either
  `TOPIC (researched fresh): ...`, `TOPIC (bank fallback): ...`, or
  `TOPIC (bank exhausted — reusing oldest used topic): ...`.

## Coexistence with AnimateDiff

No overlap and no files touched: topic research runs BEFORE script
gen (Part 1); AnimateDiff runs AFTER images (Part 3). Both features
are in the rebuilt notebooks.
