"""Reproducible hand-labelled retrieval comparison on the server's visible ledger."""
import os

from dotenv import load_dotenv

from companion import evidence, fallback_ids
from retrieval import hybrid, rank, semantic
from match import KEYS, SEEDS

# Labels denote original source material, before retrieval. Acceptance is any label in top 3.
KNOWN = [
    ("join", "How did the opening wicket fall?", ["first"]),
    ("join", "What allowed the partnership to rebuild?", ["stand","second"]),
    ("join", "Show me the extra cover drive", ["gap","join"]),
    ("join", "Where did the extra delivery come from?", ["wide","r-balls"]),
    ("join", "Does a no-ball use a legal delivery?", ["r-balls"]),
    ("join", "Who set the chase target?", ["start"]),
    ("inspection", "What is happening with the outfield?", ["inspection"]),
    ("inspection", "When did the covers come on?", ["rain"]),
    ("inspection", "Does par mean a tie?", ["r-par"]),
    ("revision", "Why would lost overs change the winning target?", ["revision","r-dls"]),
    ("revision", "What did the officials announce?", ["revision"]),
    ("revision", "How do wickets in hand affect DLS?", ["r-dls"]),
    ("latewicket", "What ended the stand?", ["latewicket"]),
    ("result", "What happened on the yorker?", ["dot"]),
    ("result", "What did the deep fielder do to the final shot?", ["last"]),
    ("result", "Did the quick single keep them moving?", ["sprint"]),
    ("join", "How did they get some breathing space?", ["stand","join"]),
    ("result", "Where did the squeeze start?", ["latewicket","dot"]),
]
UNAVAILABLE = [
    ("join","Who won the match?"),("inspection","What time will the game restart?"),
    ("revision","What is the attendance at the stadium?"),("join","What is the coach’s favourite food?"),
    ("join","What is the final score?"),("result","What was the captain’s private motivation?"),
    ("revision","Which advertising agency sponsored the shirts?"),
]


def material(key):
    pos=KEYS[key]
    messages=[m for m in SEEDS if m["pos"]<=pos]
    return pos,messages,evidence(pos,"regular",messages)


def search(method,q,corpus):
    if method=="embeddings":
        return semantic(q,corpus,3)
    if method=="hybrid":
        return hybrid(q,corpus,3)[0]
    return rank(q,corpus,method)


def evaluate():
    load_dotenv()
    methods=["keyword","tfidf"]+(["embeddings","hybrid"] if os.environ.get("GEMINI_API_KEY") else [])
    for method in methods:
        hits=0
        missed=[]
        for key,q,labels in KNOWN:
            _,_,cards=material(key)
            corpus=[c for c in cards if c["id"].startswith(("e","r-"))]
            result={c["id"] for c in search(method,q,corpus)}
            expected={label if label.startswith("r-") else "e"+str(KEYS[label]) for label in labels}
            if result & expected:
                hits+=1
            else:
                missed.append(q)
        print(f"{method}: top-3 {hits}/{len(KNOWN)}; misses: {missed}")
    abstentions=0
    for key,q in UNAVAILABLE:
        pos,msgs,cards=material(key)
        abstentions+=not fallback_ids(q,cards,msgs,pos)
    print(f"Offline assistant abstention on unavailable questions: {abstentions}/{len(UNAVAILABLE)}")


if __name__=="__main__":
    evaluate()
