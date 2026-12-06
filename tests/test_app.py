import json
import os
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

import app as web
import agent
from companion import UNKNOWN, catchup, evidence
from match import EVENTS, KEYS, LATEST, SEEDS, state


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.patch=patch.object(web,"DB",Path(self.temp.name)/"test.db")
        self.patch.start()
        self.addCleanup(self.patch.stop)
        with web.database() as db:
            web.initialise(db)
        env=patch.dict(os.environ,{"GEMINI_API_KEY":""})
        env.start()
        self.addCleanup(env.stop)
        self.client=web.app.test_client()
        self.client.get("/")
        self.v=0

    def move(self,action,**data):
        rv=self.client.post("/room",json=dict(action=action,version=self.v,**data))
        self.assertEqual(rv.status_code,200)
        self.v+=1
        return rv.json["html"]

    def ask(self,q,task="ask"):
        r=self.client.post("/answer",json=dict(task=task,question=q,version=self.v))
        self.assertEqual(r.status_code,200)
        return r.json

    def test_opening_boundary(self):
        page=self.client.get("/")
        self.assertIn("no-store",page.headers["Cache-Control"])
        for content in (page.get_data(as_text=True),json.dumps(self.ask("What do my friends disagree about?")),json.dumps(self.ask("","catch"))):
            content=re.sub(r'data-seek="\d+"', "", content)  # Earlier delivery IDs can equal a future target.
            for forbidden in ("141","138/3",SEEDS[-1]["text"],"Harriers hold on","Where did it turn?","Why did the target change if nobody scored?"):
                self.assertNotIn(forbidden,content)
        self.assertEqual(self.client.get("/static/match.json").status_code,404)
        self.assertEqual(self.client.get("/data/match.json").status_code,404)

    def test_ledger(self):
        w=KEYS["wide"]
        self.assertEqual(state(w)["balls"],state(w-1)["balls"])
        self.assertEqual(state(w)["runs"],state(w-1)["runs"]+1)
        self.assertEqual(state(KEYS["join"])["balls"],70)
        before=state(KEYS["inspection"])
        after=state(KEYS["revision"])
        self.assertEqual((before["target"],before["score"]),(169,"99/2"))
        self.assertEqual((after["score"],after["target"],after["need"],after["left"]),("99/2",141,42,24))
        self.assertEqual((state(LATEST)["runs"],state(LATEST)["margin"],state(LATEST)["left"]),(138,2,0))

    def test_future_group_evidence_never_reaches_tools(self):
        with web.database() as db, web.app.test_request_context("/"):
            r=web.room(db)
            msgs=web.visible(db,r)
        cards=evidence(r["pos"],"regular",msgs)
        high_engagement=max(SEEDS,key=lambda m:m["likes"])
        rows,_=agent.run_tool("get_group_messages",{},cards,web.MATCHES[r["match_id"]],r["pos"])
        for row in rows:
            self.assertLessEqual(row["pos"],r["pos"])
        self.assertNotIn(high_engagement["id"],{c["id"] for c in cards})
        self.assertNotIn(high_engagement["text"],json.dumps(rows,ensure_ascii=False))

    def test_reading_length_throughout_replay(self):
        for pos in range(1,LATEST+1):
            for mode in ("regular","new"):
                count=sum(len(c["text"].split()) for c in catchup(pos,mode))
                self.assertTrue(40<=count<=55,(pos,mode,count))

    def test_inspection_and_revision_question(self):
        q="Why did the target change if nobody scored?"
        self.assertIn("No change",self.ask(q)["text"])
        self.move("seek",pos=KEYS["inspection"])
        self.assertIn("yet to confirm",self.ask(q)["text"])
        html=self.move("seek",pos=KEYS["revision"])
        self.assertIn(q,html)
        self.move("question",id="m9")
        a=self.ask(q)
        self.assertEqual((a["mode"],a["pos"]),("new",KEYS["revision"]))
        self.assertTrue({"weather","r-dls","state"} <= {c["id"] for c in a["sources"]})
        self.assertIn("141",a["text"])
        self.assertIn("42 more runs from 24 balls",a["text"])

    def test_mode_preserves_score_and_catch_length(self):
        for mode in ("regular","new"):
            self.move("mode",mode=mode)
            result=self.ask("","catch")
            self.assertEqual(result["pos"],KEYS["join"])
            self.assertTrue(40<=len(result["text"].split())<=55,result["text"])
            self.assertIn("97",result["text"])

    def test_digest_isolation_and_question_rewind(self):
        marker="How many legal balls remain for our private test?"
        html=self.move("message",text=marker)
        self.assertIn(marker,html)
        self.assertRegex(html,r'data-question="u\d+"')
        other=web.app.test_client()
        self.assertNotIn(marker,other.get("/").get_data(as_text=True))
        self.assertNotIn(marker,json.dumps(other.post("/answer",json=dict(task="ask",question="group?",version=0)).json))
        self.move("next")
        self.move("question",id="u1")
        self.assertEqual(self.ask(marker)["pos"],KEYS["join"])
        self.assertNotIn(marker,self.move("back"))

    def test_unknown_and_exact_group_quotes(self):
        self.assertEqual(self.ask("What is the ticket price?")["text"],UNKNOWN)
        self.assertEqual(self.ask("Who won?")["text"],UNKNOWN)
        result=self.ask("What are my friends disagreeing about?")
        self.assertIn(SEEDS[3]["text"],result["text"])
        self.assertIn(SEEDS[4]["text"],result["text"])

    def test_rewind_hides_story_and_stale_update(self):
        self.assertIn("Where did it turn?",self.move("latest"))
        self.assertNotIn("Where did it turn?",self.move("seek",pos=KEYS["join"]))
        self.assertEqual(self.client.post("/answer",json=dict(version=self.v-1,task="catch")).status_code,409)
        self.assertEqual(self.client.post("/room",json=dict(version=self.v-1,action="latest")).status_code,409)

    def test_inflight_answer_discarded_server_side(self):
        self.move("latest")
        partner=web.app.test_client()
        partner.set_cookie("session",self.client.get_cookie("session").value)
        entered,release=threading.Event(),threading.Event()
        def delayed(*args):
            entered.set()
            release.wait(5)
            return {"text":"late result"}
        responses=[]
        with patch.object(web,"answer",delayed):
            worker=threading.Thread(target=lambda: responses.append(partner.post("/answer",json={"version":1,"task":"catch"})))
            worker.start()
            try:
                self.assertTrue(entered.wait(4))
                self.move("seek",pos=KEYS["join"])
            finally:
                release.set()
                worker.join(5)
        self.assertEqual(responses[0].status_code,409)
        self.assertNotIn(b"late result",responses[0].data)

    def test_verifier_rejects_unsupported_drafts(self):
        seen={"state":dict(id="state",title="Chase equation",text="Lanterns need 72 from 50 balls.",pos=KEYS["join"])}
        good=dict(answer="They need 72 from 50 balls.",citations=["state"],answerable=True)
        self.assertEqual(agent.verify(good,seen,"q","ask",KEYS["join"]),[])
        for bad in (dict(good,citations=["e"+str(LATEST)]),dict(good,citations=[]),
                    dict(good,answer="The new target is 141."),
                    dict(good,answer="Isha wrote “this one is already over for them”.")):
            self.assertTrue(agent.verify(bad,seen,"q","ask",KEYS["join"]),bad)

    def test_provider_failure_falls_back_and_is_not_cached(self):
        with patch.dict(os.environ,{"GEMINI_API_KEY":"unit-test-placeholder"}),patch("agent.run",side_effect=TimeoutError) as mocked:
            self.assertEqual(self.ask("How many balls remain?")["label"],"Local evidence demo")
            self.ask("How many balls remain?")
            self.assertEqual(mocked.call_count,2)

    def test_agent_loop_repairs_a_rejected_draft(self):
        from google.genai import types
        def reply(*calls):
            parts=[types.Part(function_call=types.FunctionCall(name=n,args=a)) for n,a in calls]
            content=types.Content(role="model",parts=parts)
            return SimpleNamespace(candidates=[SimpleNamespace(content=content)],function_calls=[p.function_call for p in parts])
        pos=KEYS["revision"]
        msgs=[m for m in SEEDS if m["pos"]<=pos]
        cards=evidence(pos,"regular",msgs)
        good=dict(answer="The officials shortened the chase and announced 141.",citations=["weather"],answerable=True)
        script=[reply(("get_match_state",{}),("search_cricket_rules",{"query":"DLS target"})),
                reply(("submit_answer",dict(good,answer="The new target is 150."))),
                reply(("submit_answer",good))]
        with patch.object(agent,"_client") as client,patch.dict(os.environ,{"GEMINI_API_KEY":""}):
            client.return_value.models.generate_content.side_effect=script
            stats={"calls":0,"tools":0}
            run=agent.run("ask","Why?",cards,web.DEFAULT,pos,"new",stats)
        self.assertEqual(run["draft"],good)
        self.assertEqual(stats,{"calls":3,"tools":2})
        self.assertTrue(any("Sent back" in step["detail"] for step in run["trace"]))

if __name__=="__main__":
    unittest.main()
