"""War Room server: stdlib only. Streams a live simulation to the browser (Server-Sent Events).

python server.py  ->  http://localhost:8765
"""
import json
import queue
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import predict
import sim
import world as W

WEB = Path(__file__).resolve().parent / "web"
WAIT = {}  # run id -> queue with the human's choice


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _sse_start(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def _sse(self, e):
        self.wfile.write(("data: " + json.dumps(e, default=str) + "\n\n").encode())
        self.wfile.flush()

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/index.html"):
            b = (WEB / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b)
        elif u.path == "/api/scan":
            t = W.load()
            s = W.initial_state(t, {"tariff": "hold", "spearhead": "sea"})
            m = W.metrics(s)
            self._json({"scan": W.scan(t), "metrics": m, "tripwires": W.tripwires(s, m), "moves": sim.MOVE_TEXT,
                        "spearheads": sim.SPEAR_TEXT, "assumptions": {k: str(v) for k, v in W.ASSUMPTIONS.items()},
                        "actors": [{"id": a["id"], "name": a["name"], "side": a["side"]} for a in sim.ACTORS]})
        elif u.path == "/api/runs":
            sim.RUNS.mkdir(exist_ok=True)
            out = []
            for p in sorted(sim.RUNS.glob("*.json")):
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                    out.append({"file": p.name, "kind": p.name.split("-")[0] if p.name.startswith(("synthesis", "ensemble", "flip", "xmodel", "employees", "shock", "rewind", "holdout", "strengthened", "fixinc", "anchored", "tie", "chains", "budget", "custtest", "walkout")) else "run",
                                "move_text": d.get("move_text"), "final": d.get("final"), "started": d.get("started")})
                except Exception:
                    pass
            self._json(out)
        elif u.path == "/api/run":
            self._sse_start()
            move = {"tariff": q.get("tariff", "hold"), "spearhead": q.get("spearhead", "sea"), "surcharge_pct": float(q.get("pct", 10))}
            rid = uuid.uuid4().hex[:8]
            choose = None
            if q.get("mode") == "human":
                WAIT[rid] = queue.Queue()
                def choose(opts):
                    self._sse({"type": "choose", "run": rid, "options": opts.get("options", []), "recommended": opts.get("recommended", 0)})
                    try:
                        return int(WAIT[rid].get(timeout=900))
                    except queue.Empty:
                        return opts.get("recommended", 0)
            try:
                tr = sim.run(move, seed=int(q.get("seed", 7)), emit=self._sse, choose=choose)
                name = f'{move["tariff"]}-{move["spearhead"]}-s{q.get("seed", 7)}-{time.strftime("%d%H%M%S")}.json'
                sim.save(tr, name)
                self._sse({"type": "saved", "file": name})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                self._sse({"type": "error", "error": str(e)[:300]})
            WAIT.pop(rid, None)
        elif u.path == "/api/replay":
            self._sse_start()
            d = json.loads((sim.RUNS / Path(q["file"]).name).read_text(encoding="utf-8"))
            delay = float(q.get("delay", 0.6))
            try:
                for e in d.get("events", []):
                    self._sse(e)
                    time.sleep(delay if e.get("type") in ("actor", "world", "company") else delay / 3)
                self._sse({"type": "saved", "file": q["file"]})
            except (BrokenPipeError, ConnectionResetError):
                pass
        elif u.path == "/api/predict":
            self._json(predict.questions(Path(q.get("move", "hold-sea")).name))
        elif u.path == "/api/synthesis":
            p = sim.RUNS / Path(q["file"]).name
            self._json(json.loads(p.read_text(encoding="utf-8")))
        else:
            self.send_error(404)

    def do_POST(self):
        u = urlparse(self.path)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        if u.path == "/api/choose":
            if body.get("run") in WAIT:
                WAIT[body["run"]].put(body.get("index", 0))
            self._json({"ok": True})
        elif u.path == "/api/synthesize":
            traces = [json.loads((sim.RUNS / Path(f).name).read_text(encoding="utf-8")) for f in body.get("files", [])]
            try:
                ens = sorted(sim.RUNS.glob("ensemble-*.json"))
                ens = json.loads(ens[-1].read_text(encoding="utf-8")) if ens else None
                fl = sorted(sim.RUNS.glob("flip-*.json"))
                fl = json.loads(fl[-1].read_text(encoding="utf-8")) if fl else None
                latest = {}  # newest xmodel file per actor model (names sort by time within a model)
                for f in sorted(sim.RUNS.glob("xmodel-*.json")):
                    latest[f.name.rsplit("-", 1)[0]] = f
                xm = [json.loads(f.read_text(encoding="utf-8")) for f in latest.values()] or None
                rws = sorted(sim.RUNS.glob("rewind-*.json"))
                rw = json.loads(rws[-1].read_text(encoding="utf-8")) if rws else None
                out = sim.synthesize(traces, emit=lambda e: None, ensemble=ens, flips=fl, xmodel=xm, blind=body.get("blind"), rewind=rw)
                out["runs"] = [{"file": f, "move_text": t["move_text"], "final": t["final"]} for f, t in zip(body["files"], traces)]
                name = f'synthesis-{time.strftime("%d%H%M%S")}.json'
                sim.save(out, name)
                out["file"] = name
                self._json(out)
            except Exception as e:
                self._json({"error": str(e)[:300]}, 500)
        else:
            self.send_error(404)


if __name__ == "__main__":
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"Vireon War Room on http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
