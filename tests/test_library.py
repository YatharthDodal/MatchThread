import json
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import app as web
from companion import UNKNOWN, evidence
from match import DEFAULT, DELIVERIES, MATCHES, Replay
from scorebook import scorebook, select_stats


class LedgerChecks(unittest.TestCase):
    def test_five_complete_ledgers_and_terminal_scores(self):
        expected={
            "lantern":((168,7,120),(138,3,96),"Harriers win by 2 runs"),
            "quarry":((181,5,120),(147,8,120),"Cairns win by 34 runs"),
            "orchard":((152,6,120),(154,4,112),"Finches win by 6 wickets"),
            "estuary":((139,8,120),(140,7,120),"Terns win by 3 wickets"),
            "heath":((126,9,120),(129,2,94),"Comets win by 8 wickets")}
        self.assertEqual(set(MATCHES),set(expected))
        for key,game in MATCHES.items():
            with self.subTest(key=key):
                for innings in (1,2):
                    balls=[e for e in game.events if e["innings"]==innings and e["type"] in DELIVERIES]
                    observed=(sum(e["runs"] for e in balls),sum(bool(e["wicket"]) for e in balls),sum(e["type"]=="ball" for e in balls))
                    self.assertEqual(observed,expected[key][innings-1])
                    self.assertTrue(all(e["batter"]!=e["non_striker"] and e["bowler"] and e["text"] for e in balls))
                self.assertTrue({"no_ball","wide","break","result"}<=set(e["type"] for e in game.events))
                self.assertEqual(game.ledger[-1]["result"],expected[key][2])

    def test_validator_rejects_corrupt_delivery_and_total(self):
        fixture=json.loads((Path(web.ROOT)/"data/match.json").read_text(encoding="utf8"))
        fixture["expected"][0][0]+=1
        with self.assertRaises(ValueError):
            Replay(fixture)
        fixture["expected"][0][0]-=1
        next(e for e in fixture["events"] if e["type"]=="wide")["extras"]["wide"]=0
        with self.assertRaises(ValueError):
            Replay(fixture)

    def test_visible_aggregates_and_provider_tool_inputs(self):
        for game in MATCHES.values():
            for pos in (1,9,game.keys["break"],game.keys["join"],game.latest):
                with self.subTest(match=game.id,pos=pos):
                    messages=[m for m in game.messages if m["pos"]<=pos]
                    cards=evidence(pos,"new",messages,game)
                    self.assertTrue(all(c.get("pos") is None or c["pos"]<=pos for c in cards))
                    totals=Counter()
                    for e in game.events[:pos]:
                        if e["type"] in DELIVERIES:
                            totals[e["batter"]]+=e["bat_runs"]
                    by_id={c["id"]:c for c in cards}
                    hits=[by_id[i] for i in select_stats("How many runs did the top scorer make?",cards,game.state(pos)["innings"])]
                    self.assertEqual({c["value"] for c in hits},{max(totals.values())} if totals else set())
                    for c in cards:
                        if c.get("topic")=="batter":
                            self.assertEqual(c["value"],totals[c["player"]])
                    last=game.events[-1]
                    if pos<game.latest:
                        self.assertNotIn(last["text"],[c["text"] for c in cards])
                    if pos==game.keys["join"]:
                        self.assertEqual(select_stats("How many runs were needed after the 12th over?",cards,2),[])

    def test_scorebook_over_partnership_and_bowling(self):
        for game in MATCHES.values():
            pos=game.keys["join"]
            rows=[e for e in game.events[:pos] if e["type"] in DELIVERIES and e["innings"]==2]
            cards=scorebook(game,pos)
            selected={c["id"]:c for c in cards}
            over=selected[select_stats("What happened in the 10th over?",cards,2)[0]]
            self.assertEqual(over["value"],sum(e["runs"] for e in rows if e["over"]==10))
            best=selected[select_stats("Which over changed the momentum?",cards,2)[0]]
            self.assertTrue(best["pos"]<=pos and "completed over" in best["text"])
            self.assertTrue(select_stats("Which partnership was the biggest?",cards,2))
            bowler=rows[-1]["bowler"]
            result=selected[select_stats(f"How did {bowler} bowl?",cards,2)[0]]
            self.assertEqual(result["value"],sum(bool(e["wicket"]) for e in rows if e["bowler"]==bowler))


class MatchRoomChecks(unittest.TestCase):
    def setUp(self):
        files=tempfile.TemporaryDirectory()
        self.addCleanup(files.cleanup)
        path=patch.object(web,"DB",Path(files.name)/"test.sqlite3")
        path.start()
        self.addCleanup(path.stop)
        key=patch.dict(os.environ,{"GEMINI_API_KEY":""})
        key.start()
        self.addCleanup(key.stop)
        with web.database() as db:
            web.initialise(db)
        self.client=web.app.test_client()
        self.client.get("/")
        self.version=0

    def move(self,action,**data):
        response=self.client.post("/room",json=dict(action=action,version=self.version,**data))
        self.assertEqual(response.status_code,200)
        self.version+=1
        return response.json["html"]

    def ask(self,q):
        response=self.client.post("/answer",json=dict(task="ask",question=q,version=self.version))
        self.assertEqual(response.status_code,200)
        return response.json

    def test_each_room_answers_and_rewinds(self):
        for game in MATCHES.values():
            html=self.move("select-match",match=game.id)
            self.assertIn('Simulated match',html)
            self.assertNotIn(game.ledger[-1]["result"],html)
            self.assertEqual(self.ask("How did this match finish?")["text"],UNKNOWN)
            self.assertEqual(self.ask("How many runs were needed after the 12th over?")["text"],UNKNOWN)
            self.assertEqual(self.ask("What happened in the 10th over?")["match_id"],game.id)
            self.move("latest")
            self.assertIn(game.ledger[-1]["result"],self.ask("How did this match finish?")["text"])
            self.assertTrue(self.ask("How many runs were needed after the 12th over?")["sources"])
            self.move("seek",pos=1)
            self.assertFalse(self.ask("Who is the top scorer?")["sources"])
            self.assertFalse(self.ask("What did the group say after the wicket?")["sources"])
            self.assertNotIn(game.ledger[-1]["result"],self.client.get("/").get_data(as_text=True))

    def test_legacy_room_and_reaction_migrate_once(self):
        import sqlite3
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE rooms(id TEXT PRIMARY KEY,pos INTEGER,mode TEXT,version INTEGER,revision INTEGER);
            CREATE TABLE reactions(id INTEGER PRIMARY KEY,room TEXT,pos INTEGER,text TEXT);
            INSERT INTO rooms VALUES('legacy',72,'new',4,1);
            INSERT INTO reactions VALUES(1,'legacy',72,'My original reaction.');
        """)
        for _ in range(2):
            web.initialise(db)
            db.commit()
        for table in ("rooms","reactions"):
            self.assertEqual(db.execute(f"SELECT pos,match_id FROM {table}").fetchone(),(DEFAULT.keys["join"],DEFAULT.id))

    def test_specific_delivery_and_absent_evidence(self):
        self.assertIn("cover",self.ask("What happened at 11.4?")["text"])
        self.assertEqual(self.ask("What happened at 14.2?")["text"],UNKNOWN)
        self.assertEqual(self.ask("How many runs did Mystery Guest make?")["text"],UNKNOWN)
        source=self.ask("What happened in over 12 ball 4?")["sources"][0]
        self.assertEqual(source["pos"],DEFAULT.keys["join"])
        self.assertIn("11.4",source["location"])

    def test_user_message_and_version_scoped_across_switch(self):
        self.move("message",text="Our Lanterns question?")
        previous=self.version
        other=self.move("select-match",match="quarry")
        self.assertNotIn("Our Lanterns question?",other)
        self.assertEqual(self.client.post("/answer",json=dict(version=previous,task="catch")).status_code,409)
        self.assertEqual(self.ask("How did the Lanterns finish?")["text"],UNKNOWN)
        self.assertIn("Our Lanterns question?",self.move("select-match",match="lantern"))
