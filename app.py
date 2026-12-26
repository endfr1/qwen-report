"""Local benchmark runner. No generated code is executed."""
import argparse
import json
import sqlite3
import threading
import time
import uuid
import webbrowser
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "runs.sqlite"
TASKS = {
    "Arithmetic": ("A warehouse has 48 boxes of 12 pens. It ships 157 pens, then receives 23. How many pens remain?", 442),
    "Extraction": ("Extract city and year from 'The event takes place in Hong Kong in 2027'. Use keys city and year, with an integer year.", {"city": "Hong Kong", "year": 2027}),
    "Sorting": ("Sort [14,2,14,8,3,2,21] numerically in descending order, removing duplicates.", [21,14,8,3,2]),
    "Logic": ("Ari finished before Ben. Cy finished before Ari. Dan finished after Ben. List all four names in finish order, first to last.", ["Cy","Ari","Ben","Dan"]),
    "Code trace": ("What does this Python expression evaluate to? [i*i for i in range(1,10) if i%3==1]", [1,16,49]),
    "Aggregation": ("Sum values per key in these pairs: (red,7),(blue,8),(red,-2),(blue,3),(green,4). Return an object.", {"red":5,"blue":11,"green":4}),
}
lock = threading.Lock()
stop = threading.Event()
state = dict(running=False, done=0, total=0, label="", error="")


def ollama(path, data=None):
    with closing(HTTPConnection("127.0.0.1", 11434, timeout=180 if data else 4)) as conn:
        conn.request("POST" if data else "GET", "/api/" + path,
                     json.dumps(data) if data else None, {"Content-Type":"application/json"})
        res = conn.getresponse()
        result = json.load(res)
        if res.status != 200 or "error" in result:
            raise ValueError(result.get("error", "Ollama request failed"))
        return result


def models():
    return [m["name"] for m in ollama("tags")["models"]
            if not m.get("remote_model") and "cloud" not in m["name"].lower()]


def check(task, answer):
    try:
        return json.dumps(json.loads(answer), sort_keys=True) == json.dumps(TASKS[task][1], sort_keys=True)
    except ValueError:
        return False


def measure(model, task, context, limit, iteration):
    prompt = TASKS[task][0] + " Output only the JSON value, without explanation or markdown."
    start = time.monotonic()
    result = ollama("chat", dict(model=model, stream=False, think=False,
        messages=[dict(role="user", content=prompt)],
        options=dict(seed=42, temperature=0, num_ctx=context, num_predict=limit)))
    elapsed = time.monotonic() - start
    answer = result["message"]["content"].strip()
    ns = result.get("eval_duration") or 0
    tokens = result.get("eval_count", 0)
    reason = result.get("done_reason", "")
    return dict(model=model, case=task, context=context, think=False, generation_limit=limit,
                iteration=iteration, answer=answer, expected=TASKS[task][1], prompt=prompt,
                done_reason=reason, generated_tokens=tokens, seconds=round(elapsed, 3),
                tokens_per_second=round(tokens * 1e9 / ns, 2) if ns > 0 and tokens else None,
                passed=reason != "length" and check(task, answer))


def history(entry=None):
    with closing(sqlite3.connect(DB)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, payload TEXT)")
        if entry:
            db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?)", (entry["id"], json.dumps(entry)))
            db.commit()
        else:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM sessions ORDER BY rowid DESC LIMIT 100")]


def run(config):
    session = dict(id=uuid.uuid4().hex, date=datetime.now(timezone.utc).isoformat(),
                   config=config, rows=[], status="Running")
    try:
        for i in range(config["repeats"]):
            for name in config["models"]:
                for task in TASKS:
                    if stop.is_set():
                        session["status"] = "Stopped"
                        return
                    state.update(label=f"{name} / {task}", active=session["id"])
                    row = measure(name, task, config["context"], config["limit"], i+1)
                    session["rows"].append(row)
                    history(session)
                    state.update(done=len(session["rows"]))
        session["status"] = "Complete"
    except Exception as exc:
        session.update(status="Failed", error=str(exc))
        state.update(error=str(exc))
    finally:
        try:
            history(session)
        finally:
            state.update(running=False, label="")
            lock.release()


def start(c):
    names = c.get("models")
    if not isinstance(names, list) or not 1 <= len(names) <= 4 or any(type(n)!=str for n in names):
        raise ValueError("Select 1–4 installed models")
    if len(set(names)) != len(names) or not set(names).issubset(models()):
        raise ValueError("Check installed models")
    if c.get("context") not in (2048,4096,8192) or c.get("limit") not in (64,128,256) or type(c.get("repeats"))!=int or not 1 <= c["repeats"] <= 5:
        raise ValueError("Invalid settings")
    if not lock.acquire(False):
        raise ValueError("Already running")
    stop.clear()
    state.update(running=True, done=0, total=len(names)*len(TASKS)*c["repeats"], error="", active=None)
    threading.Thread(target=run, args=(c,)).start()


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, mime="application/json", code=200):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        files = {"/":("index.html","text/html"), "/app.js":("app.js","text/javascript"),
                 "/style.css":("style.css","text/css")}
        if self.path in files:
            path, mime = files[self.path]
            return self.reply((ROOT/path).read_bytes(), mime)
        if self.path == "/state":
            return self.reply(dict(state=state.copy(), sessions=history()))
        if self.path == "/models":
            try:
                return self.reply(dict(models=models(), tasks=list(TASKS)))
            except Exception as exc:
                return self.reply(dict(error=str(exc), models=[], tasks=list(TASKS)))
        self.send_error(404)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or
            self.headers.get("Origin") != "http://"+self.server.host or
            self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        try:
            if self.path == "/stop":
                stop.set()
            elif self.path == "/run":
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 4096:
                    raise ValueError("Invalid request size")
                start(json.loads(self.rfile.read(size)))
            else:
                return self.send_error(404)
            self.reply({"ok": True})
        except Exception as exc:
            self.reply(dict(error=str(exc)), code=400)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    for old in history():
        if old["status"] == "Running":
            old["status"] = "Interrupted"
            history(old)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.host = f"127.0.0.1:{args.port}"
    url = "http://"+server.host
    print(url, flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    server.serve_forever()
