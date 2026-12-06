"""Evidence building, the live agent entry point and the offline fallback."""
import json
import logging
import os
import re
import time
from collections import defaultdict, deque
from functools import lru_cache

import agent
from match import DEFAULT, FEATURED, MATCHES, RULES, digest
from retrieval import rank, tokens
from scorebook import scorebook, select_stats

UNKNOWN = "There isn’t enough evidence at your screen position to answer that yet."
OFFLINE = "Local evidence demo"
LOG = logging.getLogger("matchthread.ai")
LIMIT_PER_HOUR = 80
_USAGE = defaultdict(deque)


def record(id_, title, text, pos=None, search="", **extra):
    return dict(id=id_, title=title, text=text, pos=pos, search=f"{title} {text} {search}", **extra)


def evidence(pos, mode, messages, game=DEFAULT):
    s = game.state(pos)
    team = s["team"]
    new = mode == "new"
    cards = []
    def add(key, title, text, search=""):
        cards.append(record(key, title, text, pos, search))
    if s["status"] == "result":
        add("state", "Final score", f"{team} finished on {s['score']}. {s['result']}.", "result winner won lost margin")
    elif s["innings"]==1:
        add("state","First innings",f"{team} have scored {s['runs']} runs for {s['wickets']} wickets after {s['overs']} overs. "+(f"The chase target is {s['target']}." if s["target"] else f"There are {s['left']} legal balls left in the innings."))
    else:
        add("state", "Chase equation", f"{team} have scored {s['runs']} runs and lost {s['wickets']} wickets. They need {s['need']} more runs from {s['left']} balls." if new else
            f"{team} are {s['score']} after {s['overs']} overs, needing {s['need']} from {s['left']} balls.", "score position requirement runs needed balls remaining left overs target")
    if s["status"] in {"rain", "inspection"}:
        add("weather", "Awaiting the officials", f"Play has stopped. The winning target is still {s['original']}. The officials have yet to confirm how much time will be lost or how many balls will remain.", "rain restart inspection target change nobody scored revised confirmed when")
    elif s["target"] != s["original"]:
        cards.append(record("weather", "Official announcement",
            f"Nobody added runs during the break. Time was lost, so the officials shortened {team}’ turn to bat and changed the winning target from {s['original']} to {s['target']}." if new else
            f"Lost playing time reduced the chase to {s['limit']//6} overs. The announced DLS target changed from {s['original']} to {s['target']}, with no change to the score during the break.",
            game.keys["revision"], "rain revised announcement target change nobody scored shortened overs"))
    elif s["target"] is not None:
        add("weather", "Current target", f"The target at this moment is {s['target']}. No change has been announced.", "rain revised target change nobody scored announced")
    cards.extend(scorebook(game,pos))
    for e in game.moments(pos):
        cards.append(record("e"+str(e["id"]), e["title"], e["text"], e["id"], e["tag"]))
    for rule in RULES:
        cards.append(record(rule["id"], rule["title"], rule["text"], url=rule["url"]))
    for m in messages:
        cards.append(record(m["id"], m["name"], m["text"], m["pos"], "group friend reaction discussion", quote=True))
    return cards


def catchup(pos, mode, game=DEFAULT):
    s = game.state(pos)
    team, opponent = s["team"], game.first
    ms = game.moments(pos)
    if game.id!=FEATURED or s["innings"]==1:
        lead=f"{team} have scored {s['runs']} runs for {s['wickets']} wickets after {s['overs']} overs."
        prior=next((e for e in reversed(ms) if e["id"]<pos and e["innings"]==s["innings"]),ms[-1])
        middle=(f"At {prior['overs']} overs the score was {prior['score']}. "
                + ("A wicket brought a new batter to the middle." if prior.get("wicket") else "That is the earlier checkpoint for this innings."))
        if s["result"]:
            tail=f"{s['result']}. Revisit the partnership and the last wicket to see how the scoring opportunities changed."
        elif s["status"]=="break":
            tail=f"The innings is complete. The chasing side now needs {s['target']} runs from twenty overs to win."
        elif s["innings"]==1:
            tail=f"There are {s['left']} legal balls available. Watch how often the batters find the boundary as they set the target."
        else:
            tail=f"The target is {s['target']}. They need {s['need']} more runs from {s['left']} balls to win from here."
        return [record("lead","Score at your screen",lead,pos),record("context",prior["title"],middle,prior["id"]),record("next","Match situation",tail,pos)]
    earlier = next((m for m in reversed(ms) if m["id"] < pos and m["key"] in
                    {"first","second","stand","revision","latewicket","dot"}), next(e for e in ms if e["key"]=="start"))
    lead = (f"{team} have scored {s['runs']} runs and lost {s['wickets']} wickets." if mode == "new"
            else f"{team} are {s['score']} after {s['overs']} overs.")
    middle = {"stand":"Asha and Dev rebuilt the innings after the second wicket, finding gaps between the boundary shots.",
              "second":"The second wicket brought Asha and Dev together, with the chase still taking shape under the lights.",
              "first":f"The early edge to slip gave {opponent} a breakthrough and brought a new batter to the middle.",
              "start":f"{opponent} set the original target under the lights, leaving {team} to decide when to take risks.",
              "revision":f"The officials reduced the chase to {s['limit']//6} overs after the interruption, giving {team} fewer opportunities to build another partnership.",
              "latewicket":"The long-on catch broke the partnership and left a new batter trying to pick up the pace.",
              "dot":"The yorker in the last over used a precious delivery without adding a run to the score."}[earlier["key"]]
    tail = f"With {s['need']} runs needed from {s['left']} balls, watch whether {team} keep taking singles or look for the rope."
    if s["status"] in {"rain","inspection"}:
        tail = f"The target remains {s['target']}. Watch for the officials’ next announcement on how many deliveries {team} will get when play resumes."
    if s["status"] == "revised":
        tail = f"The confirmed target is {s['target']}. {team} now need {s['need']} from {s['left']} balls to win, so every quiet delivery matters."
    if s["status"]=="chasing" and mode=="new":
        tail=f"{team} need {s['need']} more runs in {s['left']} balls. Watch whether they run between the wickets or hit the ball to the boundary."
    if s["left"]==0 and s["status"]!="result":
        tail=f"All the scheduled balls have been used. {team} are on {s['runs']} against a winning target of {s['target']}. The result announcement comes next."
    if s["status"] == "result":
        tail = f"{opponent} won by {s['margin']} runs. Revisit the last over to see how quickly {team} ran out of scoring opportunities."
    return [record("lead","Score at your screen",lead,pos),record("context",earlier["title"],middle,earlier["id"]),
            record("next","Chase requirement",tail,pos)]


def room_quotes(messages, pos, game=DEFAULT):
    return [m["id"] for m in digest(messages,pos,game)["quotes"]]


def fallback_ids(q, cards, messages, pos, game=DEFAULT):
    q = q.lower()
    snapshot=game.state(pos)
    if any(team.lower() in q for other in MATCHES.values() if other.id!=game.id for team in (other.first,other.chase)):
        return []
    if re.search(r"finish|final score|winner|who won|result",q):
        return ["state"] if snapshot["status"]=="result" else []
    group = re.search(r"friend|group|disagree|debate|room saying|chat",q)
    if group:
        if "wicket" in q:
            cutoff=next((e["id"] for e in reversed(game.events[:pos]) if e.get("wicket")),None)
            if not cutoff:
                return []
            wicket=game.state(cutoff)
            return [m["id"] for m in messages if m["pos"]>=cutoff
                    and game.state(m["pos"])["innings"]==wicket["innings"]
                    and game.state(m["pos"])["balls"]<=wicket["balls"]+6][:2]
        return room_quotes(messages,pos,game)
    stats=select_stats(q,cards,snapshot["innings"])
    if stats is not None:
        return stats
    if re.search(r"par score|\bpar\b",q):
        return ["r-par"]
    if re.search(r"target|\bdls\b|rain|inspection|nobody scored|restart",q):
        if re.search(r"weather forecast|predict|exact time|what time|when will",q):
            return []
        return ["weather","r-dls","state"] if any(c["id"]=="weather" for c in cards) else ["r-dls","state"]
    if re.search(r"wide|no.ball|legal deliver|balls in an over",q):
        return ["r-balls"]
    if re.search(r"how many|score|need|balls left|equation|remaining",q) and not re.search(r"career|average|crowd|spectator|attendance|predict|will|win probability|probability|centur|temperature|how many (?:sixes|fours|boundaries)",q):
        if re.search(r"winner|won|result|final score",q) and game.state(pos)["status"] != "result":
            return []
        if re.search(r"runs|balls|overs|wickets|score|equation|need|remaining",q):
            return ["state"]
    if re.search(r"\b(won|winner|margin|result|lost by)\b",q):
        return ["state"] if game.state(pos)["status"]=="result" else []
    hits = rank(q,[c for c in cards if c["id"].startswith("e")])
    if hits:
        best = hits[0]
        overlap = set(tokens(q)) & set(tokens(best["search"]))
        if len(overlap)>=2 or overlap & {"partnership","yorker","slip","wicket","rebuild","drive","covers","boundary"}:
            return [best["id"]]
    return []


def within_limit(scope):
    """Keep one visitor from draining the shared model quota."""
    now, used = time.monotonic(), _USAGE[scope]
    while used and now - used[0] > 3600:
        used.popleft()
    if len(used) >= LIMIT_PER_HOUR:
        return False
    used.append(now)
    return True


@lru_cache(maxsize=256)
def live_answer(session_scope, pos, mode, revision, task, question, visible_messages, match_id):
    """Only verified results are cached: a failure raises and is retried next time."""
    game=MATCHES[match_id]
    messages=json.loads(visible_messages)
    cards=evidence(pos,"regular",messages,game)+agent.extra_cards(game,pos)
    if not within_limit(session_scope):
        raise RuntimeError("Hourly limit reached")
    started=time.monotonic()
    stats={"calls":0,"tools":0}
    try:
        run=agent.run(task,question,cards,game,pos,mode,stats)
    finally:
        LOG.info("task=%s calls=%d tools=%d elapsed_ms=%d",task,stats["calls"],stats["tools"],
                 round((time.monotonic()-started)*1000))
    draft,seen=run["draft"],run["seen"]
    rows=[seen[i] for i in dict.fromkeys(draft["citations"])][:6]
    open_question=seen.get(draft.get("open_question") or "")
    return dict(text=draft["answer"].strip(), sources=public(rows), label=f"Live AI · {run['model']}",
                written=True, answerable=draft["answerable"], trace=run["trace"],
                meta=dict(calls=stats["calls"],tools=stats["tools"],seconds=round(time.monotonic()-started,1)),
                open_question=dict(id=open_question["id"],name=open_question["title"],text=open_question["text"])
                              if open_question and open_question.get("quote") else None)


def public(rows):
    return [{k:v for k,v in r.items() if k in {"id","title","pos","url","text"}} for r in rows]


def offline_answer(pos, mode, task, question, messages, game):
    """Deterministic answer from the same cut-off evidence, used without a model."""
    mode="regular" if mode=="regular" else "new"
    if task=="digest":
        summary=digest(messages,pos,game)
        rows=[record(m["id"],m["name"],m["text"],m["pos"],quote=True) for m in summary["quotes"]]
        return dict(text=summary["text"],sources=public(rows),label=OFFLINE)
    cards=catchup(pos,mode,game) if task=="catch" else evidence(pos,mode,messages,game)
    by_id={c["id"]:c for c in cards}
    ids=["lead","context","next"] if task=="catch" else fallback_ids(question,cards,messages,pos,game)
    rows=[by_id[i] for i in ids]
    return dict(text=" ".join(f'{r["title"]} said “{r["text"]}”' if r.get("quote") else r["text"] for r in rows) or UNKNOWN,
                sources=public(rows), label=OFFLINE)


def answer(session_scope, pos, mode, revision, task, question, visible_messages, match_id=FEATURED):
    if os.environ.get("GEMINI_API_KEY"):
        try:
            return live_answer(session_scope,pos,mode,revision,task,question,visible_messages,match_id)
        except Exception as exc:
            LOG.warning("provider_fallback reason=%s",type(exc).__name__)
    return offline_answer(pos,mode,task,question,json.loads(visible_messages),MATCHES[match_id])
