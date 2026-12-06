# Presenting MatchThread

## 30-second pitch

“I join the Lanterns’ chase at 11.4. My cousin is two balls ahead. If I open the group chat to ask what I missed, her reaction might give away the next wicket. MatchThread lets me set the room to the ball on my screen. I can catch up, ask what a decision means and read my friends' reactions to that same moment. When the game ends for me, those moments become the match story.”

## A 90-second walkthrough

| Time | Action and talking point |
| --- | --- |
| 0–20 s | Tap **Guided demo**, then **Catch me up**. “97/2 tells me where the Lanterns are. The earlier partnership tells me how they got there.” On a phone, tap **Watch group**. Expand **Read the reactions** to show Kabir backing singles and Isha wanting a boundary. |
| 20–35 s | Tap **Next stop**, then **Advance to inspection**. The Lanterns are 99/2 after 12 overs. Switch to **New Fan**. “The officials are inspecting the ground. There is no new target to explain yet.” |
| 35–60 s | Tap **Next stop**. The same 99/2 now faces an announced target of 141 in 16 overs. Tap **Explain at 12.0 ov** on Isha’s question. “Nobody scored during the break. The Lanterns now need 42 from 24.” Expand **Based on**. Inspect **Official announcement**, then **Return to match**. |
| 60–75 s | Type a fresh question, such as “Does a wide use one of those balls?” in the group. Tap its explanation. Point to the exact source and the live or local label shown on screen. |
| 75–90 s | Tap **Next stop → Open story**. The Harriers won by two runs. Revisit **14.1 ov** and read Kabir’s reaction to the new batter. The result disappears when you rewind. |

## How the assistant works

Say it as five steps.

1. **Cut off.** Python builds the evidence up to your ball. The model never receives anything later, so it cannot leak it.
2. **Plan.** Gemini must call tools before answering. It picks from match state, event search, rule search, scorebook and group messages.
3. **Retrieve (RAG).** Event and rule search rank records by meaning (Gemini embeddings) and by words (TF-IDF), then fuse the two rankings.
4. **Write.** The model submits an answer with the IDs it relied on, in Regular, New Fan or Hinglish.
5. **Verify and repair.** Python rejects unknown IDs, unsupported numbers and altered quotes, tells the model why, and lets it rewrite. If that fails, you get the offline answer.

Open **How the agent got this** under any answer to show these steps live. On 18 labelled questions, TF-IDF found the right evidence for 16 and embeddings for 18.

**Why not let the model do everything?** Scores and targets must be exact, so Python owns them. The model owns understanding the question and explaining it.

**Why no agent framework or vector database?** The corpus is a few hundred short records and the loop is about 80 lines, so I can explain every decision in it.

**What can still go wrong?** The verifier proves a number exists in the evidence, not that the sentence uses it correctly. The free model tier can be slow or refuse requests. Details are in [EVALUATION.md](EVALUATION.md).

## Questions to expect

**Why does this need AI?** A score widget can subtract runs. The harder task is deciding whether “what changed?” refers to a rule, the match situation or a disagreement in the room. The assistant can choose and combine those sources for a question the designer did not write. Exact scores stay with Python. The small offline corpus also shows how far rules and retrieval alone can take the prototype.

**Why Flask?** Python can fold the match ledger, rank text and call the SDK in one process. Jinja gives the first page a readable scoreboard immediately. Small JavaScript updates preserve the feeling of staying in the same room.

**How do you avoid spoilers?** Every delivery and announcement has an ordered event ID. The server filters first, even when two events share the same over. Each request gets the current session and version. On rewind, old answers disappear and delayed replies cannot overwrite the new screen.

**Why would this fit Dream11?** Its public watch-along positioning puts creators, discussion and the live match together. A returning viewer needs enough context to participate without reading ahead. A viewer-controlled catch-up would be a testable addition to that experience. [Dream Sports announcement](https://www.dreamsports.group/media-and-blog/dream11-pivots-from-gaming-to-a-sports-entertainment-platform)

**What would you test with fans next?** Give people streams with deliberately different delays. Ask them to identify the target during inspection, explain the chase after confirmation and rejoin a disagreement. Measure time to a correct answer, accidental reveals, whether a representative quote feels fair and how often viewers need help finding their own ball.

## Roadmap

1. **Working prototype.** Five fictional two-innings matches, viewer-scoped evidence, contextual explanations, isolated reactions, retrieval evaluation, bounded provider integration, local fallback and a post-match story.
2. **Proposed opt-in watch-along pilot.** Invite a small consenting group, let fans join real shared rooms, and test stream-position selection, moderation, retention controls and whether source-backed digests help. Compare task completion with the ordinary watch-along.
3. **Production live feed requirements.** Obtain feed rights and authoritative target announcements. Handle corrections, delivery reordering, delayed streams, abandoned games and innings changes. Add durable shared storage, deletion and moderation workflows, per-room serving budgets, latency monitoring and broader cricket-language evaluations before expanding access.
