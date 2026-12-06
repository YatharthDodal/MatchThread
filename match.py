"""Private, validated two-innings replays and their viewer-scoped projections."""
import json
import re
from collections import Counter
from pathlib import Path

ICC = "https://www.icc-cricket.com/about/cricket/rules-and-regulations/duckworth-lewis-stern"
LAWS = "https://www.lords.org/mcc/the-laws-of-cricket"
RULES = [
    dict(id="r-dls", title="ICC · Interrupted chases", text="DLS takes account of the overs available and wickets in hand when time is lost. A revised winning target applies once the officials announce it.", url=ICC),
    dict(id="r-par", title="ICC · Par score", text="Par is the score for a tie if the chase is stopped at that point. The winning target for a resumed innings is a separate announcement.", url=ICC),
    dict(id="r-balls", title="MCC · The over", text="Six valid deliveries make an over. A wide or no-ball adds an extra and does not use up a legal delivery.", url="https://www.lords.org/getmedia/a4ef9f77-2a25-4f5b-a286-4601f08e6334/Laws-of-Cricket-2017-Code-4th-Edition-%282026%29_5.pdf#page=26"),
    dict(id="r-wicket", title="MCC · Getting out", text="A wicket means a batter is out, for example bowled, caught, leg before wicket, run out or stumped. An innings ends when 10 wickets fall.", url=LAWS),
    dict(id="r-lbw", title="MCC · Leg before wicket", text="LBW means the batter's body stopped a ball that would have hit the stumps, subject to conditions on where it pitched and struck.", url=LAWS),
    dict(id="r-boundary", title="MCC · Boundaries", text="A boundary is worth 4 runs if the ball touches the ground before the rope and 6 runs if it clears the rope without bouncing.", url=LAWS),
    dict(id="r-powerplay", title="T20 · Powerplay", text="In a full T20 innings the first 6 overs are the powerplay, when only 2 fielders may stand outside the inner circle.", url=""),
    dict(id="r-bowlerlimit", title="T20 · Bowling limit", text="In a full T20 innings one bowler may bowl at most 4 overs.", url=""),
    dict(id="r-freehit", title="T20 · Free hit", text="The delivery after a no-ball is a free hit: the batter cannot be out bowled or caught from it.", url=""),
    dict(id="r-rate", title="Glossary · Required run rate", text="Required run rate is how many runs the chasing side needs, on average, from each remaining over.", url=""),
    dict(id="r-strike", title="Glossary · Rotating the strike", text="Rotating the strike means taking singles or other odd runs so both batters keep facing and the score keeps moving.", url=""),
    dict(id="r-dot", title="Glossary · Dot ball", text="A dot ball is a delivery from which no run is scored. In a chase, dots raise the pressure.", url=""),
    dict(id="r-target", title="Glossary · Target", text="The chasing side's target is one run more than the first side scored, unless officials announce a revised target. Finishing one run short is a tie.", url=""),
]



DELIVERIES = {"ball", "wide", "no_ball"}
FEATURED = "lantern"


class Replay:
    def __init__(self, data):
        self.id = data["id"]
        self.first, self.chase = data["teams"]
        self.ground = data["ground"]
        self.events = data["events"]
        self.messages = data["messages"]
        self.keys = {e["key"]: e["id"] for e in self.events if "key" in e}
        self.latest = len(self.events)
        self.ledger = []
        self._validate(data)
        if len({m["id"] for m in self.messages}) != len(self.messages):
            raise ValueError("Duplicate reaction ID")
        for m in self.messages:
            self.state(m["pos"])

    def _validate(self, data):
        innings = runs = wickets = balls = 0
        limit = data["overs"] * 6
        status, original, target, result, margin = "opening", None, None, None, None
        first_score = None
        for index, event in enumerate(self.events, 1):
            kind = event["type"]
            if event["id"] != index or status == "result":
                raise ValueError("Invalid event order")
            if kind in {"start", "chase"}:
                if (kind, status) not in {("start","opening"), ("chase","break")}:
                    raise ValueError("Invalid innings boundary")
                innings += 1
                status = "batting" if innings == 1 else "chasing"
                team = self.first if innings == 1 else self.chase
                opposition = self.chase if innings == 1 else self.first
                lineup = data["rosters"][team]
                ends = list(lineup[:2])
                runs = wickets = balls = 0
                bowler_balls = Counter()
                over_bowler = previous_bowler = None
                free_hit = False
            elif kind in DELIVERIES:
                if status not in {"batting","chasing","revised"} or balls >= limit or wickets >= 10 or (innings==2 and runs>=target):
                    raise ValueError("Delivery outside play")
                legal = kind == "ball"
                if (event["over"],event["ball"]) != (balls//6+1,balls%6+1):
                    raise ValueError("Incorrect delivery label")
                if [event["batter"],event["non_striker"]] != ends or event["bowler"] not in data["rosters"][opposition]:
                    raise ValueError("Player assignment inconsistent with strike")
                if over_bowler is None:
                    over_bowler = event["bowler"]
                    if over_bowler == previous_bowler:
                        raise ValueError("Consecutive overs by one bowler")
                if over_bowler != event["bowler"]:
                    raise ValueError("Bowler changed mid-over")
                extras = event["extras"]
                if extras != {"wide": int(kind=="wide"), "no_ball": int(kind=="no_ball")} or event["runs"] != event["bat_runs"]+sum(extras.values()) or event["bat_runs"] < 0:
                    raise ValueError("Invalid run allocation")
                if event["wicket"]:
                    if not legal or free_hit or event["wicket"]["batter"] != ends[0]:
                        raise ValueError("Invalid dismissal")
                    wickets += 1
                    if wickets < 10:
                        ends[0] = lineup[wickets+1]
                if event["bat_runs"] % 2:
                    ends.reverse()
                runs += event["runs"]
                if legal:
                    balls += 1
                    bowler_balls[over_bowler] += 1
                    if bowler_balls[over_bowler] > 24:
                        raise ValueError("Bowler exceeded T20 allocation")
                    if balls % 6 == 0:
                        ends.reverse()
                        previous_bowler, over_bowler = over_bowler, None
                    free_hit=False
                elif kind=="no_ball":
                    free_hit=True
            elif kind=="break" and status=="batting":
                if (balls!=limit and wickets!=10) or [runs,wickets,balls]!=data["expected"][0]:
                    raise ValueError("First innings total inconsistent")
                first_score=f"{runs}/{wickets}"
                original=target=runs+1
                status="break"
            elif kind=="rain" and status=="chasing":
                status="rain"
            elif kind=="inspection" and status=="rain":
                status="inspection"
            elif kind=="revision" and status=="inspection":
                if not balls < event["limit"] < limit or event["target"]<=runs:
                    raise ValueError("Invalid announced allocation")
                target,limit,status=event["target"],event["limit"],"revised"
            elif kind=="result" and status in {"chasing","revised"}:
                if [runs,wickets,balls]!=data["expected"][1] or (balls<limit and runs<target and wickets<10):
                    raise ValueError("Incomplete chase")
                status="result"
                if runs>=target:
                    margin=10-wickets
                    result=f"{self.chase} win by {margin} wickets"
                elif runs==target-1:
                    margin=0
                    result="Match tied"
                else:
                    margin=target-1-runs
                    result=f"{self.first} win by {margin} runs"
                winning_side=self.chase if runs>=target else self.first if margin else None
                unit="wickets" if runs>=target else "runs"
                if event.get("outcome")!={"winner":winning_side,"margin":margin,"unit":unit}:
                    raise ValueError("Recorded result disagrees with the ledger")
            else:
                raise ValueError(f"Unexpected {kind} during {status}")
            if event["innings"]!=innings:
                raise ValueError("Wrong innings")
            self.ledger.append(dict(pos=index,runs=runs,wickets=wickets,balls=balls,overs=f"{balls//6}.{balls%6}",
                score=f"{runs}/{wickets}",target=target,original=original,limit=limit,left=limit-balls,
                need=max(0,target-runs) if innings==2 else None,status=status,margin=margin,
                innings=innings,team=team,first_score=first_score,result=result))
        if status!="result":
            raise ValueError("Missing final result")

    def state(self, pos):
        if type(pos) is not int or not 1<=pos<=self.latest:
            raise ValueError("Invalid position")
        return self.ledger[pos-1]

    def moments(self, pos):
        return [dict(e,overs=self.state(e["id"])["overs"],score=self.state(e["id"])["score"])
                for e in self.events[:pos] if "title" in e]


MATCHES = {}
for path in sorted((Path(__file__).parent/"data").glob("*.json")):
    replay=Replay(json.loads(path.read_text(encoding="utf-8")))
    MATCHES[replay.id]=replay
DEFAULT=MATCHES[FEATURED]
EVENTS, KEYS, LATEST, SEEDS=DEFAULT.events,DEFAULT.keys,DEFAULT.latest,DEFAULT.messages
state, moments=DEFAULT.state,DEFAULT.moments


def is_question(text):
    return text.rstrip().endswith("?") or bool(re.match(r"^(why|how|what|who|when|where|does|did|is there|can you)\b",text.strip(),re.I))


def digest(messages,pos,game=DEFAULT):
    keys=game.keys
    if game.id==FEATURED and pos>=keys["join"]:
        if pos>=keys["dot"]:
            text,ids="The group is tracing the squeeze back through the last two overs.",["m11","m12"]
        elif pos>=keys["latewicket"]:
            text,ids="Meera sees runs in the gaps. Kabir thinks the new batter changes that equation.",["m10","m11"]
        elif pos>=keys["revision"]:
            text,ids="The room is making sense of the shorter chase.",["m8","m9"]
        elif pos>=keys["rain"]:
            text,ids="The covers have interrupted the debate. The room is waiting for official news.",["m7","m8"]
        else:
            text,ids="Kabir backs the singles. Isha wants to attack the short boundary.",["m4","m5"]
        quotes=[m for key in ids for m in messages if m["id"]==key]
    else:
        quotes=messages[-2:]
        text=("Latest in the group: "+quotes[-1]["name"]+" asks about this moment." if quotes and is_question(quotes[-1]["text"])
              else f'{quotes[-1]["name"]}: “{quotes[-1]["text"]}”' if quotes else "The room has yet to react.")
    return dict(text=text,quotes=quotes,question=next((m for m in reversed(messages) if is_question(m["text"])),None),
                newest=next((m for m in reversed(messages) if m["name"]=="You"),None))


def story(pos,messages,game=DEFAULT):
    if game.state(pos)["status"]!="result":
        return []
    if game.id==FEATURED:
        readings=[(game.keys["revision"],"A shorter runway","The new limit put more weight on each remaining delivery."),
                  (game.keys["latewicket"],"A partnership ends","A change of batter may have made it harder to rotate the strike."),
                  (game.keys["dot"],"One ball without a run","The dot narrowed the available scoring options.")]
    else:
        last_wicket=next(e for e in reversed(game.events[:pos]) if e.get("wicket") and e["innings"]==2)
        readings=[(game.keys["break"],"The target is set","The first innings set the pace the chasing side would need."),
                  (last_wicket["id"],"A change in the middle","The incoming batter had to judge the pace with fewer balls remaining.")]
    cards=[]
    for n,title,reading in readings:
        s=game.state(n)
        fact=game.events[n-1]["text"]
        if s["innings"]==2:
            fact+=f" At {s['score']}, {s['team']} needed {s['need']} from {s['left']}."
        cards.append(dict(pos=n,title=title,reading=reading,overs=s["overs"],fact=fact,
                          message=next((m for m in messages if m["pos"]==n),None)))
    return cards
