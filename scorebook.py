"""Evidence derived exclusively from deliveries the viewer has reached."""
from collections import Counter, defaultdict
import re

from match import DELIVERIES


def scorebook(game, pos):
    visible = game.events[:pos]
    cards = []

    def add(key, title, text, event, **fields):
        cards.append(dict(id="stat-"+key, title=title, text=text, pos=event["id"],
                          innings=event["innings"], search=f"{title} {text}", **fields))

    for innings, team in enumerate((game.first, game.chase),1):
        deliveries=[e for e in visible if e["innings"]==innings and e["type"] in DELIVERIES]
        if not deliveries:
            continue
        prefix=f"{innings}-"
        batting, bowling, overs = {}, {}, defaultdict(list)
        stands=[]
        for e in deliveries:
            overs[e["over"]].append(e)
            label=f"{e['over']-1}.{e['ball']}"
            add(prefix+"ball-"+str(e["id"]),f"{team} · delivery {label}",e["text"],e,
                topic="delivery",over=e["over"],ball=e["ball"])
            batter=batting.setdefault(e["batter"],Counter())
            batter["runs"]+=e["bat_runs"]
            batter["balls"]+=e["type"]!="wide"
            batter["pos"]=e["id"]
            bowler=bowling.setdefault(e["bowler"],Counter())
            bowler["runs"]+=e["runs"]
            bowler["balls"]+=e["type"]=="ball"
            bowler["wickets"]+=bool(e["wicket"])
            bowler["pos"]=e["id"]
            pair=tuple(sorted([e["batter"],e["non_striker"]]))
            if not stands or stands[-1]["pair"]!=pair:
                stands.append(dict(pair=pair,runs=0,balls=0))
            stand=stands[-1]
            stand["runs"]+=e["runs"]
            stand["balls"]+=e["type"]=="ball"
            stand["end"]=e
        last=deliveries[-1]
        s=game.state(last["id"])
        def counts(rows):
            return (sum(e["bat_runs"] in {4,6} for e in rows),
                    sum(e["type"]=="ball" and e["runs"]==0 for e in rows),
                    sum(sum(e["extras"].values()) for e in rows),
                    sum(bool(e["wicket"]) for e in rows))
        boundaries,dots,extras,wickets=counts(deliveries)
        wides=sum(e["type"]=="wide" for e in deliveries)
        fours=sum(e["bat_runs"]==4 for e in deliveries)
        add(prefix+"counts",f"{team} · {s['overs']} ov",
            f"{team} have hit {boundaries} boundaries ({fours} fours and {boundaries-fours} sixes), faced {dots} legal dot balls, received {extras} extras ({wides} wides and {extras-wides} no-balls) and lost {wickets} wickets.",last,topic="counts")
        for name,stats in batting.items():
            add(prefix+"bat-"+name,name+" · batting",f"{name} made {stats['runs']} from {stats['balls']} balls in the {team} innings up to your screen.",
                visible[stats["pos"]-1],topic="batter",player=name,value=stats["runs"])
        for name,stats in bowling.items():
            balls=stats["balls"]
            add(prefix+"bowl-"+name,name+" · bowling",f"{name} took {stats['wickets']} wickets for {stats['runs']} runs in {balls//6}.{balls%6} overs against {team} up to your screen.",
                visible[stats["pos"]-1],topic="bowler",player=name,value=stats["wickets"],conceded=stats["runs"])
        stand=max(stands,key=lambda a:a["runs"])
        add(prefix+"stand",f"{team} · partnership",f"The largest visible stand in the {team} innings is {stand['runs']} runs from {stand['balls']} legal balls between {' and '.join(stand['pair'])}.",
            stand["end"],topic="partnership")
        for n,rows in overs.items():
            end=rows[-1]
            summary=game.state(end["id"])
            runs=sum(e["runs"] for e in rows)
            boundaries,dots,extras,wickets=counts(rows)
            completed=sum(e["type"]=="ball" for e in rows)==6
            text=f"Over {n} of the {team} innings {'brought' if completed else 'has so far brought'} {runs} runs and {wickets} {'wicket' if wickets==1 else 'wickets'}, with {boundaries} {'boundary' if boundaries==1 else 'boundaries'}, {dots} {'dot ball' if dots==1 else 'dot balls'} and {extras} {'extra' if extras==1 else 'extras'}. The score reached {summary['score']}."
            add(prefix+"over-"+str(n),f"{team} · over {n}",text,end,topic="over",over=n,complete=completed,value=runs)
            if innings==2 and completed:
                add(prefix+"need-"+str(n),f"End of over {n} · {team}",
                    f"At the end of over {n}, {team} were {summary['score']} and needed {summary['need']} more runs from {summary['left']} balls against the then-current target of {summary['target']}.",
                    end,topic="requirement",over=n)
        completed=[c for c in cards if c.get("topic")=="over" and c["innings"]==innings and c["complete"]]
        if completed:
            best=max(completed,key=lambda c:c["value"])
            add(prefix+"momentum",best["title"],f"One possible swing was over {best['over']}: its {best['value']} runs made it the most expensive completed over of the {team} innings so far (earliest if tied). That is a scoring comparison, not a prediction.",
                visible[best["pos"]-1],topic="momentum")
    return cards


def select_stats(question,cards,current_innings):
    """None delegates to other evidence. An empty list means relevant evidence is unavailable."""
    q=question.lower()
    stats=[c for c in cards if c.get("topic")]
    selected=1 if re.search(r"first innings|1st innings",q) else 2 if re.search(r"second innings|2nd innings|the chase",q) else current_innings
    scope=[c for c in stats if c["innings"]==selected]
    def topic(name):
        return [c for c in scope if c["topic"]==name]
    notation=re.search(r"\b(\d{1,2})\.([1-6])\b",q)
    numbered=re.search(r"over\s+(\d{1,2})\s*[,/-]?\s*ball\s+([1-6])\b",q)
    if notation or numbered:
        match=notation or numbered
        over=int(match[1])+int(notation is not None)
        return [c["id"] for c in topic("delivery") if c["over"]==over and c["ball"]==int(match[2])]
    ordinal=re.search(r"(\d+)(?:st|nd|rd|th)?\s*(?:completed )?over\b|\bover\s+(\d+)\b",q)
    if ordinal:
        n=int(next(g for g in ordinal.groups() if g))
        required=bool(re.search(r"need|require|remaining|left to|to win",q))
        return [c["id"] for c in topic("requirement" if required else "over") if c["over"]==n]
    if re.search(r"momentum|turning point|where did it turn|expensive over|changed the game",q):
        return [c["id"] for c in topic("momentum")]
    if re.search(r"partnership|biggest stand|best stand|highest stand",q):
        return [c["id"] for c in topic("partnership")]
    if re.search(r"top scor|highest scor|most runs|leading batter|best batter",q):
        pool=topic("batter") if "innings" in q or "chase" in q else [c for c in stats if c["topic"]=="batter"]
        if not pool:
            return []
        highest=max(c["value"] for c in pool)
        return [c["id"] for c in pool if c["value"]==highest][:4]
    if re.search(r"most wickets|best bowl|leading bowl|top bowl",q):
        pool=topic("bowler") if "innings" in q else [c for c in stats if c["topic"]=="bowler"]
        return [max(pool,key=lambda c:(c["value"],-c["conceded"]))["id"]] if pool else []
    named=[c for c in stats if c.get("player") and (c["player"].lower() in q or re.search(r"\b"+re.escape(c["player"].split()[0].lower())+r"\b",q))]
    if named:
        role="bowler" if re.search(r"bowl|conced|wickets did",q) else "batter" if re.search(r"bat|runs did|scor",q) else None
        return [c["id"] for c in named if role is None or c["topic"]==role][:4]
    if re.search(r"how many (runs|wickets|balls) did|how (did|was) .+ (bat|bowl)|what did .+ score",q):
        return []
    if re.search(r"how many|count|total|number of",q) and re.search(r"boundar|\bfours\b|sixes|dot balls|extras|wides|no.balls|wickets",q):
        return [c["id"] for c in topic("counts")]
    return None
