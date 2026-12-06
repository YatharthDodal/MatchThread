# MatchThread

A mobile-first cricket room for viewers who join late or watch on a delay. The room opens inside the Lanterns’ fictional chase at Lantern Oval with the screen paused at 11.4 overs. Switch match opens four more original two-innings replays. All five matches, teams, players and group reactions are fictional.

## Run on Windows

From this workspace, start the prepared environment with the following PowerShell command.

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [the local match room](http://127.0.0.1:8000/). Stop a foreground server with Ctrl+C. A fresh browser profile or incognito session gets its own room. A page refresh keeps the current screen position and messages.

For a fresh checkout, install Python 3.14 and run these commands from the project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe app.py
```

### Environment

| Setting | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Optional server-side key from Google AI Studio. A blank value starts the deterministic, evidence-backed demo. |
| `GEMINI_MODEL` | Optional model override. Default `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite` if a call fails. |
| `SECRET_KEY` | Signs a cookie containing a random room ID. Locally a key is created under `instance/`. Render generates a secret through the Blueprint. |
| `HOST`, `PORT` | Waitress binds to loopback on port 8000 locally. Render sets the public bind address and supplies its port. |
| `MATCHTHREAD_DATA` | Optional directory for SQLite and the local signing key. Defaults to `instance/`. |

Edit the local `.env` and restart to enable the model. Ask the rain question, then expand **Based on** and **How the agent got this**. A **Live AI** label means a model draft passed the verifier. **From the match record · offline** means Python selected the passages, which also happens on quota errors, timeouts or a draft that cannot be verified. Evaluator messages are scoped to a cookie. With live AI on, the question and evidence up to your screen, including room messages, are sent to Google.

## Explore the room

Choose **Guided demo → Catch me up → Next stop**. Advance from the rain stoppage to the inspection, then compare the announcement at the same over. Under The Pavilion, open Isha's question and inspect its sources. Advance to the finish, open the story and revisit the reaction at a turning point. **Return to match** restores your prior position.

On phones, **Watch group** opens the conversation directly below the scoreboard. **Ask about this match** accepts over, player, partnership and group questions. Over questions default to the current innings. Say “first innings” to look back. A match-wide top scorer is calculated from all deliveries you have reached.

Use the previous and next controls for individual events, the slider to seek, and Play to advance every 2.8 seconds. Arrow keys step outside text boxes and controls. Space plays or pauses. Guided stops advance only when selected. The latest available event is the end of a completed replay. Your screen starts earlier and advances independently.

## Architecture

- The five JSON ledgers under `data/` are private server input. `match.py` validates innings transitions, strike, bowling allocation, legal deliveries, extras, declared totals and final margins. A wide and an announcement have IDs independent of legal ball count. The fixture supplies the officials' target.
- `app.py` serves Jinja pages and room fragments. SQLite persists the viewer's position, mode, revision and reactions. A write transaction checks the room version to avoid overwriting a newer view. Visible messages are selected inside the session and cutoff before the assistant runs.
- `companion.py` builds evidence at the viewer's cutoff, calls the agent and holds the offline fallback. `scorebook.py` derives player, over and partnership figures.
- `agent.py` is the Gemini agent. For a typed question the model must first pick from five read-only tools (match state, event search, rule search, scorebook, group messages), then submit an answer with citations. `verify` rejects unknown citations, numbers absent from the evidence, altered quotations and over-long text, and sends the reasons back for a rewrite. Budget: 4 model turns, 6 tool calls. Catch-up and group summary skip planning because their inputs are known.
- `retrieval.py` is the RAG layer: Gemini embeddings and TF-IDF fused by reciprocal rank, over records already filtered to the cutoff. It falls back to TF-IDF without a key.
- `static/app.js` handles position, mode, forms and async answers. A room change clears the answer, aborts the pending request and increments an epoch. Server version and client epoch checks cover delayed replies.
- Waitress serves the single Flask process on Windows and Linux. The process-local LRU cache holds up to 256 answers. Match, session, position, mode, message revision, visible messages, task and question are inputs. Evaluator-entered text stays out of application logs.

## Deploy a new service on Render

1. Put this project in a **new** GitHub or GitLab repository. Include the top-level Python files, `data/`, `static/`, `templates/`, requirements and `render.yaml`. The supplied `.gitignore` excludes secrets, the local virtual environment, QA captures and private room data.
2. In the Render Dashboard, choose **New → Blueprint**, connect the new repository and select its branch. The repository root contains the Blueprint. Review the single new free web service and select **Deploy Blueprint**. [Render Blueprint setup](https://render.com/docs/infrastructure-as-code)
3. Render installs `requirements.txt`, starts `python app.py` and checks `/health`. After deployment, open the assigned HTTPS URL in a private browser. Verify the 11.4 opening, post a message, then check a fresh independent session. Submit the public root URL.
4. To enable the live model, set `GEMINI_API_KEY` in the service's environment and restart. Check the live label on the public URL before submitting.

The free-service filesystem is ephemeral. Reviewers get isolated rooms during the demo, and a redeploy can clear saved sessions. Longer retention requires a persistent disk mounted at `MATCHTHREAD_DATA` or a shared database. [Render disk documentation](https://render.com/docs/disks)

## Reproduce verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe evaluate.py
```

With the app running and Chrome installed, use a separate PowerShell window for the optional browser suite.

```powershell
.\.venv\Scripts\python.exe -m pip install selenium
.\.venv\Scripts\python.exe tests\browser_journey.py
```

Selenium uses a compatible ChromeDriver. Set `CHROMEDRIVER` to a local driver path if discovery is unavailable. `MATCHTHREAD_URL` can point the browser suite at a deployed instance. Screenshots go to ignored `.qa/`.

Research, measurements, the interview script and the submission note are in [RESEARCH.md](RESEARCH.md), [EVALUATION.md](EVALUATION.md), [INTERVIEW.md](INTERVIEW.md) and [SUBMISSION.md](SUBMISSION.md).
