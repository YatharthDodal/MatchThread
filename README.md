# MatchThread

**Catch up to your screen, not past it.**

MatchThread is a mobile-first, spoiler-protected cricket match room for fans joining a chase late or watching on a delayed stream. Every scoreboard figure, match moment, watch-group message, and AI answer is strictly locked to the delivery on your screen.

---

## Why MatchThread?

When you are even two overs behind live play, opening a score app or checking a group chat can instantly spoil a wicket or the final result. MatchThread synchronizes the entire second-screen experience to **your** timeline:

- **Zero spoilers beyond your screen:** Future deliveries, wickets, rain announcements, results, and group reactions are filtered out on the server before anything reaches your browser or the AI.
- **20-second catch-up:** Reconstruct what changed, why the target shifted, and what to watch next without scrolling through dozens of messages.
- **Built for every kind of fan:** Switch explanations on the fly between **Regular**, **New Fan**, and **Hinglish** modes.

---

## Key Features

### 1. Spoiler-Safe Replay & Timeline Control
- Opens inside the featured **Lanterns vs Harriers** chase at **Lantern Oval**, paused at **11.4 overs** (`97/2`).
- Step ball-by-ball (**Prev** / **Next**), scrub anywhere with the slider, or press **Play** to advance every `2.8` seconds.
- Keyboard shortcuts: **Left / Right arrows** step through events (outside inputs/controls), and **Space** toggles Play/Pause.
- **Switch match** loads five original two-innings T20 simulations (`1,184` total validated events):

| Match | Ground | ID | Events |
| --- | --- | --- | --- |
| **Lanterns vs Harriers** *(Featured)* | Lantern Oval | `lantern` | 226 |
| **Terns vs Skiffs** | Estuary Field | `estuary` | 248 |
| **Comets vs Brambles** | Heath Common | `heath` | 222 |
| **Finches vs Larches** | Orchard Green | `orchard` | 240 |
| **Flints vs Cairns** | Quarry End | `quarry` | 248 |

### 2. Grounded AI Companion (with Deterministic Offline Fallback)
- **Ask the match** answers questions about overs, batters, bowlers, partnerships, DLS target revisions, rules, and watch-group chatter.
- Uses a bounded Gemini tool-calling agent ([`agent.py`](agent.py)) backed by hybrid RAG ([`retrieval.py`](retrieval.py): Gemini `gemini-embedding-001` embeddings + TF-IDF fused via reciprocal rank).
- **Verified before display:** A Python verifier rejects unknown citations, unsupported numbers, altered group quotes, or over-long responses and requests a rewrite.
- **No API key required to try:** Leaving `GEMINI_API_KEY` blank runs a deterministic, evidence-backed offline mode (`From the match record · offline`). Adding a key switches verified answers to **Live AI**, with inspectable **Based on** sources and **How the agent got this** traces.

### 3. Three Vocabulary Modes
- **Regular:** Crisp cricket English with standard terminology.
- **New Fan:** Warm, plain-English explanations that clarify cricket terms in a few words.
- **Hinglish:** Conversational Hindi in Roman script mixed with English cricket terms (e.g., explaining rain delays and revised targets naturally).

### 4. The Pavilion (Spoiler-Scoped Watch Group)
- Read fictional watch-group banter (`Kabir`, `Isha`, `Meera`) up to your exact ball, request an AI summary (**Summarise with AI**), or click an open question to jump straight to the moment it was asked.
- Post your own reactions at your current screen position—persisted in an isolated per-session SQLite room.

---

## Quick Start

### Prerequisites
- Python **3.14** (tested on Python `3.14.5`)

### Run Locally (Windows PowerShell)

If you already have `.venv` prepared in this workspace:

```powershell
.\.venv\Scripts\python.exe app.py
```

For a fresh setup:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe app.py
```

### Run Locally (macOS / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)** in your browser (health check available at `/health`). Stop the server with `Ctrl+C`.

> **Tip:** Open a fresh incognito/private window to test an isolated session with its own screen position and messages. Refreshing a page preserves your current position, mode, and posted reactions.

---

## Guided Tour (2-Minute Walkthrough)

1. Click **Guided demo → Catch me up → Next stop** to walk through the opening chase (`11.4`), the rain stoppage, the ground inspection (`12.0`), and the revised DLS target announcement (`141` off `16` overs).
2. Notice how the **Target** badge and **Official update** card distinguish between unannounced inspection states and official revisions.
3. In **The Pavilion**, open **Isha's** unanswered question to jump to its exact delivery in **New Fan** mode, then expand **Based on** and **How the agent got this** beneath the answer.
4. Try switching to **Hinglish** and asking *"Can we still win this?"* or *"What happened in the first innings?"*.
5. Jump to the finish (**Jump to latest**), open **Post-match story → Where did it turn?**, revisit a turning point, and use **Return to match** to restore your position.

---

## Configuration

Copy [`.env.example`](.env.example) to `.env` and adjust any optional settings:

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(blank)* | Optional Google AI Studio API key. Blank runs the deterministic offline evidence demo. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Optional model override (falls back to `gemini-3.1-flash-lite` on failure). |
| `SECRET_KEY` | *(auto-generated)* | Signs the session cookie holding your room ID. Created automatically under `instance/` locally. |
| `HOST` | `127.0.0.1` | Server bind address (`0.0.0.0` in Render). |
| `PORT` | `8000` | Waitress listening port. |
| `MATCHTHREAD_DATA` | `instance/` | Directory for `room.sqlite3` and the local `.session-key`. |

> **Privacy note:** With `GEMINI_API_KEY` set, your typed question and the visible match evidence up to your screen (including room messages) are sent to Google's Gemini API. Evaluator-entered text is excluded from application logs.

---

## Architecture

```text
Browser (static/app.js + templates/)
   │  Optimistic concurrency: room version (HTTP 409) + client epoch abort
   ▼
Flask + Waitress (app.py)
   │  Session-scoped SQLite (rooms + reactions), strict pos <= cutoff filtering
   ├──▶ Replay Engine & Rules (match.py, data/*.json)
   │       Validates innings, strike, bowling caps, extras, targets & margins
   ├──▶ Live Scorebook (scorebook.py)
   │       Computes batting, bowling, overs, partnerships & requirements up to pos
   └──▶ Companion & Agent (companion.py, agent.py, retrieval.py)
           ├─ Hybrid RAG: Gemini embeddings + TF-IDF (reciprocal rank fusion)
           ├─ Bounded Gemini loop: max 4 turns, 6 tool calls, 25s deadline
           └─ Python verifier (citations, digits, verbatim quotes) + LRU cache (256)
```

| File | Responsibility |
| --- | --- |
| [`app.py`](app.py) | Flask routes (`/`, `/health`, `/room`, `/answer`), Waitress server, SQLite room persistence & version checks |
| [`match.py`](match.py) | Loads and validates the 5 private JSON match ledgers in [`data/`](data/), state snapshots, milestones, and cricket rules |
| [`scorebook.py`](scorebook.py) | Deterministic player, partnership, over-by-over, and run-rate calculations up to the viewer's cutoff |
| [`companion.py`](companion.py) | Cutoff evidence assembly, 256-entry answer cache, and deterministic offline fallback |
| [`agent.py`](agent.py) | Bounded Gemini agent with 5 read-only tools (`get_match_state`, `search_match_events`, `search_cricket_rules`, `read_scorebook`, `get_group_messages`) and output verifier |
| [`retrieval.py`](retrieval.py) | Cutoff-filtered hybrid retrieval (Gemini embeddings + `scikit-learn` TF-IDF) with offline TF-IDF fallback |
| [`static/app.js`](static/app.js) | Client state, transport controls, replay timer, mode switching, and stale-request cancellation |
| [`evaluate.py`](evaluate.py) | 25-case retrieval and offline abstention benchmark |

---

## Verification & Tests

Run the automated server unit tests (`21` tests covering spoiler boundaries, scoring, session isolation, stale `409` handling, verifier rejections, and all five matches):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run the retrieval and abstention benchmark:

```powershell
.\.venv\Scripts\python.exe evaluate.py
```

Optional end-to-end browser verification (with the app running locally and Chrome installed):

```powershell
.\.venv\Scripts\python.exe -m pip install selenium
.\.venv\Scripts\python.exe tests\browser_journey.py
```

*(Set `CHROMEDRIVER` if driver discovery is unavailable, or `MATCHTHREAD_URL` to target a deployed instance. Screenshots are written to `.qa/`.)*

---

## Deploy on Vercel

This repository is configured for Vercel's Python/Flask runtime via [`vercel.json`](vercel.json), [`.python-version`](.python-version), and [`app.py`](app.py):

1. Go to **[vercel.com/new](https://vercel.com/new)**, select **Import Git Repository**, and pick **`YatharthDodal/MatchThread`**.
2. Leave the **Framework Preset** as **Other** / **Flask** (Vercel automatically detects `app.py` and `requirements.txt`).
3. Under **Environment Variables**, add:
   - `SECRET_KEY` — a long random string so Flask session cookies verify consistently across serverless instances.
   - `GEMINI_API_KEY` *(optional)* — your Google AI Studio key for **Live AI** mode.
4. Click **Deploy**.

> **Serverless storage note:** On Vercel (`VERCEL=1`), `app.py` automatically writes SQLite to `/tmp/matchthread` because the project directory is read-only. `/tmp` is ephemeral and scoped to each warm function instance, so room state is not shared across scaled instances or cold starts. For a single persistent container with optional mounted disk storage, use Render below.

---

## Deploy on Render

This repository includes a ready-to-use [`render.yaml`](render.yaml) Blueprint:

1. In the **Render Dashboard**, choose **New → Blueprint** and connect this GitHub repository (`main` branch).
2. Review the web service configuration (`pip install -r requirements.txt`, `python app.py`, health check `/health`) and click **Deploy Blueprint**.
3. *(Optional)* Add `GEMINI_API_KEY` in the service's Environment tab and redeploy/restart to enable **Live AI** responses.

> **Note:** Render's free-tier filesystem is ephemeral, so restarts/redeploys clear `instance/room.sqlite3`. Mount a persistent disk and point `MATCHTHREAD_DATA` to it if you need durable room state across deploys.

---

## Project Documentation

- [RESEARCH.md](RESEARCH.md) — Desk research, fan pain points, competitive comparison, and product decisions
- [EVALUATION.md](EVALUATION.md) — Retrieval metrics, live-model spot checks, server/browser verification, and known limits
- [INTERVIEW.md](INTERVIEW.md) — Walkthrough and product/engineering interview notes
- [SUBMISSION.md](SUBMISSION.md) — Project summary note
