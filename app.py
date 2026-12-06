"""MatchThread's single service entry point."""
import json
import logging
import os
import secrets
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, jsonify, render_template, request, session

from companion import answer
from match import DEFAULT, DELIVERIES, FEATURED, MATCHES, digest, is_question, story

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
app = Flask(__name__)
default_data = Path(tempfile.gettempdir()) / "matchthread" if os.getenv("VERCEL") else ROOT / "instance"
instance = Path(os.getenv("MATCHTHREAD_DATA") or default_data)
instance.mkdir(parents=True, exist_ok=True)
DB = instance / "room.sqlite3"
keyfile = instance / ".session-key"
if not os.getenv("SECRET_KEY") and not keyfile.exists():
    try:
        with keyfile.open("x") as handle:
            handle.write(secrets.token_hex(32))
    except FileExistsError:
        pass
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or keyfile.read_text(),
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("RENDER")=="true" or os.environ.get("VERCEL_ENV") in ("production", "preview"),
                  MAX_CONTENT_LENGTH=4096)
logging.basicConfig(level=logging.INFO)


@contextmanager
def database():
    db = sqlite3.connect(DB, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialise(db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS rooms (
            id TEXT PRIMARY KEY, pos INTEGER, mode TEXT, version INTEGER, revision INTEGER
        );
        CREATE TABLE IF NOT EXISTS reactions (
            id INTEGER PRIMARY KEY, room TEXT, pos INTEGER, text TEXT
        );
        CREATE INDEX IF NOT EXISTS room_messages ON reactions(room, pos, id);
    """)
    # Old positions started at the chase. Move them once when adding match scope.
    db.execute("BEGIN IMMEDIATE")
    for table in ("rooms","reactions"):
        columns={r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        if "match_id" not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN match_id TEXT NOT NULL DEFAULT 'lantern'")
            db.execute(f"UPDATE {table} SET pos=pos+?",(DEFAULT.keys["start"]-1,))


with database() as db:
    initialise(db)


def room(db):
    if "room" not in session:
        session["room"] = secrets.token_urlsafe(24)
    sid = session["room"]
    db.execute("INSERT OR IGNORE INTO rooms(id,pos,mode,version,revision) VALUES(?, ?, 'regular', 0, 0)", (sid,DEFAULT.keys["join"]))
    return dict(db.execute("SELECT * FROM rooms WHERE id=?", (sid,)).fetchone())


def visible(db, r):
    game=MATCHES[r["match_id"]]
    messages = [dict(m) for m in game.messages if m["pos"] <= r["pos"]]
    rows = db.execute("SELECT id,pos,text FROM reactions WHERE room=? AND match_id=? AND pos<=? ORDER BY pos,id",(r["id"],game.id,r["pos"]))
    messages.extend(dict(id="u"+str(m["id"]),pos=m["pos"],name="You",text=m["text"],likes=0) for m in rows)
    for m in messages:
        m["overs"] = game.state(m["pos"])["overs"]
        m["innings"] = game.state(m["pos"])["innings"]
        m["question"] = is_question(m["text"])
    return sorted(messages,key=lambda m:m["pos"])


def context(db, r):
    pos=r["pos"]
    game=MATCHES[r["match_id"]]
    s=game.state(pos)
    msgs=visible(db,r)
    recent=[e for e in game.events[:pos] if e["innings"]==s["innings"] and e["type"] in DELIVERIES]
    deliveries=[e for e in recent if e["over"]==recent[-1]["over"]]
    chasing=s["innings"]==2
    rates=dict(
        current=f'{s["runs"]*6/s["balls"]:.1f}' if s["balls"] else None,
        required=f'{s["need"]*6/s["left"]:.1f}' if chasing and s["left"] and s["status"]!="result" else None,
        progress=min(100,round(100*s["runs"]/s["target"])) if chasing else None)
    return dict(rates=rates,s=s,game=game,choices=MATCHES.values(), mode=r["mode"], version=r["version"], messages=msgs,
                digest=digest(msgs,pos,game), moments=game.moments(pos), here=game.events[pos-1],
                deliveries=deliveries, latest=game.latest, scrub_limit=260, story=story(pos,msgs,game))


@app.after_request
def headers(response):
    if request.endpoint != "static":
        response.headers["Cache-Control"]="private, no-store, max-age=0"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="same-origin"
    return response


@app.get("/health")
def health():
    return {"status":"ok"}


@app.get("/")
def index():
    with database() as db:
        return render_template("index.html",**context(db,room(db)))


def input_data():
    if not request.is_json:
        abort(415)
    data=request.get_json()
    if not isinstance(data,dict):
        abort(400)
    return data


def short_text(data, key, limit):
    value=data.get(key)
    if not isinstance(value,str) or not 0<len(value.strip())<=limit:
        abort(400)
    return value.strip()


@app.post("/room")
def change():
    data=input_data()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        r=room(db)
        if data.get("version")!=r["version"]:
            abort(409)
        action=data.get("action")
        pos,mode,revision=r["pos"],r["mode"],r["revision"]
        game=MATCHES[r["match_id"]]
        if action=="select-match":
            game=MATCHES.get(data.get("match")) if isinstance(data.get("match"),str) else None
            if game is None:
                abort(400)
            pos=game.keys["join"]
        elif action=="next":
            pos=min(game.latest,pos+1)
        elif action=="back":
            pos=max(1,pos-1)
        elif action=="latest":
            pos=game.latest
        elif action=="scrub":
            n=data.get("pos")
            if type(n) is not int or not 1<=n<=260:
                abort(400)
            pos=min(n,game.latest)
        elif action=="seek":
            n=data.get("pos")
            if type(n) is not int or not 1<=n<=game.latest:
                abort(400)
            pos=n
        elif action=="mode" and data.get("mode") in ("regular","new","hinglish"):
            mode=data["mode"]
        elif action=="question":
            m=next((m for m in visible(db,r) if m["id"]==data.get("id")),None)
            if not m:
                abort(400)
            pos,mode=m["pos"],"new" if mode=="regular" else mode
        elif action=="message":
            db.execute("INSERT INTO reactions(room,match_id,pos,text) VALUES(?,?,?,?)",(r["id"],game.id,pos,short_text(data,"text",280)))
            revision+=1
        elif action=="demo-start":
            game=DEFAULT
            pos,mode=game.keys["join"],"regular"
        elif action=="demo-next":
            pos=next((game.keys[k] for k in ("rain","inspection","revision","result") if k in game.keys and game.keys[k]>pos),game.latest)
        else:
            abort(400)
        db.execute("UPDATE rooms SET pos=?,mode=?,revision=?,match_id=?,version=version+1 WHERE id=?",(pos,mode,revision,game.id,r["id"]))
        return jsonify(html=render_template("room.html",**context(db,room(db))))


@app.post("/answer")
def ask():
    data=input_data()
    with database() as db:
        r=room(db)
        if r["version"]!=data.get("version"):
            abort(409)
        msgs=visible(db,r)
    task=data.get("task")
    if task not in ("ask","catch","digest"):
        abort(400)
    q=short_text(data,"question",320) if task=="ask" else task
    result=answer(r["id"],r["pos"],r["mode"],r["revision"],task,q,json.dumps(msgs,sort_keys=True),r["match_id"])
    with database() as db:
        if room(db)["version"]!=r["version"]:
            abort(409)
    game=MATCHES[r["match_id"]]
    sources=[dict(c,location=f"Innings {game.state(c['pos'])['innings']} · {game.state(c['pos'])['overs']} ov") if c.get("pos") else c for c in result["sources"]]
    return jsonify(**dict(result,sources=sources), match_id=game.id, version=r["version"], pos=r["pos"], mode=r["mode"])


if __name__=="__main__":
    from waitress import serve
    serve(app,host=os.getenv("HOST","127.0.0.1"),port=int(os.getenv("PORT","8000")),threads=8)
