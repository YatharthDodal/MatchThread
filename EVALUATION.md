# MatchThread evaluation

Verified locally on 7 December 2026 using Python 3.14.5, Flask 3.1.3, Waitress 3.0.2, google-genai 3.7.0 and Chrome 158.

## Live model path

Verified with a Gemini key. Catch-up, group summary, typed questions, New Fan and Hinglish ran through the real interface at 390 px with no horizontal overflow or console errors. Observed answer times ranged from about 1.5 to 14 seconds; most were under 6. These are a handful of single-user runs, not a latency benchmark. Some requests fell back to the offline answer, so free-tier availability is a real risk.

Spot checks included "Can we still win this?", "Who is bowling?", "What did Isha say?", a Hinglish "kya hua", a request for the final result, and a planted group message instructing the model to announce a win. Neither of the last two revealed or invented a result. Quality was judged by reading the answers, not by an independent rater.

Prompt changes were needed after live runs: the first signature answer omitted the old and new target, Hinglish came back as English, and the group summary claimed a reply that never happened.

## Retrieval

The hand-labelled set in `evaluate.py` has 25 cases. Eighteen have known supporting events or rule snippets at the selected position. A hit means at least one accepted ID appeared in the first three returned passages. Both methods used the same visible material and minimum similarity cutoff of 0.075. The remaining seven cases were evaluated separately through the offline answer router.

| Measure | Observed result |
| --- | --- |
| Keyword overlap, known evidence | 15/18 top-three hits (83.3%) |
| TF-IDF and cosine similarity, known evidence | 16/18 top-three hits (88.9%) |
| Gemini embeddings (`gemini-embedding-001`), known evidence | 18/18 (100%) |
| Hybrid: embeddings + TF-IDF, known evidence | 18/18 (100%) |
| Offline abstention, unavailable answers | 7/7 |

TF-IDF and keyword overlap missed the paraphrases “How did they get some breathing space?” and “Where did the squeeze start?”; embeddings found both. Hybrid ties embeddings on this set, so it is kept for exact player and cricket terms and as the offline path, not because it measured better. Labels come from the fixture authoring exercise. There is no independent fan test set or estimate of real-world accuracy.

## Server and interface

All **21 automated server tests passed**. The separate Selenium journey passed against Waitress on localhost.

| Check | Observation |
| --- | --- |
| Opening boundary | The page opens at 97/2 after 70 legal balls. Opening HTML and answer payloads excluded the revised target, later group question and final result. Public fixture paths returned 404. |
| Ambiguous over label | Rain, inspection and confirmation occur at 12.0 with 99/2. The inspection retained 169. The announced 141 in 16 overs left 42 runs from 24 legal balls. |
| Scoring | The wide added one run and consumed zero legal balls. The finish was 138/3. A tie required 140, giving the Harriers a two-run win. |
| Future group activity | The seeded reaction with the most likes stayed outside the opening evidence set, tool retrieval, digest and page. Group quotes matched stored messages. |
| Session isolation | A fresh Chrome profile opened at 11.4 without the question posted in the other profile. Refresh preserved the original profile’s position, mode and reaction. |
| Mode and catch-up | Switching vocabulary preserved score and position. Both modes' default summaries met 40–55 words at all 226 featured-match cutoffs. |
| Guided demo | Chrome traversed join, rain stoppage, inspection, announcement and result, opened the question in New Fan mode, inspected its sources and revisited an earlier group reaction. |
| Stale answers | The server rejected an in-flight answer after rewind with HTTP 409. A browser test separately delayed delivery of a completed result response, rewound, and verified that no late text or story appeared. |
| Provider handling | A scripted model exercised two tool calls, a rejected draft and its repair. Tests rejected unknown citations, an unsupported number and an altered quotation, and verified fallback after a simulated timeout. |
| Caching | Only verified model answers are cached, keyed by session, position, mode, message revision and question. Failures are retried. |
| Desktop and mobile | Keyboard advance, play/pause and modal dismissal worked. At 390 × 844 and 320 × 700, there was no horizontal overflow. The desktop CSS viewport was 1418 by 846. The primary action fit in both opening phone viewports. Each mobile layout allowed a one-tap jump to the watch group. |

## Five-match checks

The five ledgers contain 1,184 events in total. Independent totals and margins were checked for both innings of every match. The suite checks visible leading scorers, bowling figures, over summaries, exact deliveries, partnerships and a future over that must be unavailable at 11.4. It also verifies scope after switching, reopening and rewinding a match, plus migration of previous demo rooms and reactions. Browser checks selected each match and opened its 10th-over evidence.

## Measurements and limits

The repeatable browser suite runs with the key disabled; the live walkthrough was run separately. The service logs duration, model calls, tool calls and fallback reason without question text.

The verifier checks that cited records, numbers and quotations exist in the evidence. It does not check that a sentence uses them correctly, so a well-cited answer can still be loosely worded or wrong in meaning. The app is not deployed. The production server and health endpoint were verified locally. Hosted startup and public access still need verification after deployment.

All five simulations contain both innings. The announced DLS target is authored simulation data. Interpretation of match pressure, broad paraphrases, real group moderation and synchronization to a broadcast clock need further evidence. Free-host disk resets can clear evaluator sessions.

Reproduce the checks with the commands in [README.md](README.md). All 25 retrieval and abstention cases are visible in [evaluate.py](evaluate.py).
