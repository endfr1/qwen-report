"""Local benchmark runner. No generated code is executed."""
import argparse
import monitor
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
MATH = {
    "Discount": ("A 120 dollar jacket is reduced by 25%, then taxed at 10%. Return the final price as a JSON integer.",99),
    "Mean": ("Return the arithmetic mean of 4, 11, 17, 20 as a JSON integer.",13),
    "Equation": ("Solve 3*x + 17 = 62. Return x as a JSON integer.",15),
    "Fractions": ("Add 5/12 and 3/8. Return the reduced fraction as an array [numerator, denominator].",[19,24]),
    "Distance": ("A cyclist rides 18 km/h for 90 minutes and then 12 km/h for 30 minutes. Return total km as an integer.",33),
    "Counting": ("How many different 3-person teams can be chosen from 8 people? Return one integer.",56),
}
CODE = {
    "Slice": ("Evaluate list(range(9))[7:1:-2] in Python. Return a JSON array.",[7,5,3]),
    "SQL": ("Table t(x) contains 2,2,3,5,NULL. Return [COUNT(x), COUNT(DISTINCT x), SUM(x)] as JSON.",[4,3,12]),
    "Loop": ("In Python x=1. Repeat x=2*x+1 exactly four times. Return the final integer.",31),
    "Mutation": ("Python: a=[1,2]; b=a; b.append(3); a[0]=9. Return b as a JSON array.",[9,2,3]),
    "Mapping": ("Python: return the dict {str(i):i*i for i in range(3)} as a JSON object.",{"0":0,"1":1,"2":4}),
    "Queue": ("Start with an empty FIFO queue. Push 4, push 7, pop, push 5. Return the queue front to back as JSON.",[7,5]),
}
SUITES = {"General":list(TASKS), "Math":list(MATH), "Programming":list(CODE)}
TASKS.update(MATH)
TASKS.update(CODE)
LM = "LM Studio / "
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


def studio(path, data=None):
    with closing(HTTPConnection("127.0.0.1", 1234, timeout=480 if data else 4)) as conn:
        conn.request("POST" if data else "GET", "/api/v0/" + path,
                     json.dumps(data) if data else None, {"Content-Type":"application/json"})
        response = conn.getresponse()
        payload = json.load(response)
        if response.status != 200 or "error" in payload:
            raise ValueError(str(payload.get("error", "LM Studio request failed")))
        return payload


def models():
    found = []
    try:
        found.extend(local_ollama())
    except (OSError, ValueError, KeyError):
        pass
    try:
        found.extend(LM + m["id"] for m in studio("models")["data"] if m.get("type") in ("llm","vlm"))
    except (OSError, ValueError, KeyError):
        pass
    return found


def local_ollama():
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
    if model.startswith(LM):
        result = studio("chat/completions", dict(model=model[len(LM):], stream=False,
            messages=[dict(role="user",content=prompt)], temperature=0, seed=42,
            max_tokens=limit, reasoning_effort="none"))
        choice = result["choices"][0]
        answer = (choice["message"].get("content") or "").strip()
        reason = choice.get("finish_reason")
        return dict(model=model, case=task, context=result.get("model_info",{}).get("loaded_context_length"),
                    think=None, generation_limit=limit, iteration=iteration, prompt=prompt,
                    expected=TASKS[task][1], answer=answer, done_reason=reason,
                    seconds=round(time.monotonic()-start,3),
                    generated_tokens=result.get("usage",{}).get("completion_tokens",0),
                    tokens_per_second=result.get("stats",{}).get("tokens_per_second"),
                    passed=reason!="length" and check(task,answer))
    result = ollama("chat", dict(model=model, stream=False, think=False, keep_alive="2m",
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
                   config=config, rows=[], status="Running", samples=[], version=2)
    done, watcher = monitor.monitor(session["samples"])
    try:
        for i in range(config["repeats"]):
            for name in config["models"]:
                for task in SUITES[config.get("suite","General")]:
                    if stop.is_set():
                        session["status"] = "Stopped"
                        return
                    state.update(label=f"{name} / {task}", active=session["id"])
                    row = measure(name, task, config["context"], config["limit"], i+1)
                    row["hardware"] = monitor.latest.copy()
                    session["rows"].append(row)
                    history(session)
                    state.update(done=len(session["rows"]))
                if not name.startswith(LM) and any(m.startswith(LM) for m in config["models"]):
                    ollama("generate", dict(model=name, keep_alive=0, stream=False))
        session["status"] = "Complete"
    except Exception as exc:
        session.update(status="Failed", error=str(exc))
        state.update(error=str(exc))
    finally:
        done.set()
        watcher.join(4)
        try:
            history(session)
        finally:
            state.update(running=False, label="")
            lock.release()


def start(c):
    names = c.get("models")
    if c.get("suite","General") not in SUITES:
        raise ValueError("Unknown test suite")
    if not isinstance(names, list) or not 1 <= len(names) <= 4 or any(type(n)!=str for n in names):
        raise ValueError("Select 1–4 installed models")
    if len(set(names)) != len(names) or not set(names).issubset(models()):
        raise ValueError("Check installed models")
    if c.get("context") not in (2048,4096,8192) or c.get("limit") not in (64,128,256) or type(c.get("repeats"))!=int or not 1 <= c["repeats"] <= 5:
        raise ValueError("Invalid settings")
    if not lock.acquire(False):
        raise ValueError("Already running")
    stop.clear()
    state.update(running=True, done=0, total=len(names)*len(SUITES[c.get("suite","General")])*c["repeats"], error="", active=None)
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
                 "/v2.js":("v2.js","text/javascript"), "/style.css":("style.css","text/css"),
                 "/icon.svg":("icon.svg","image/svg+xml"), "/preview.png":("preview.png","image/png")}
        if self.path in files:
            path, mime = files[self.path]
            return self.reply((ROOT/path).read_bytes(), mime)
        if self.path == "/state":
            return self.reply(dict(state=state.copy(), sessions=history(), hardware=monitor.latest.copy()))
        if self.path == "/hardware":
            return self.reply(monitor.latest.copy() if state["running"] else monitor.sample())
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
