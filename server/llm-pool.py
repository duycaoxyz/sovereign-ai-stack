#!/usr/bin/env python3
"""llm-pool: one OpenAI-compatible port (:8085) in front of the GPU-HOST worker cards, for sub-agents.

2026-11-02 (the operator: "fix the llm-pool to use 8080 only"): one worker, card A :8080 (Qwen3.6-35B-A3B MTP + vision,
4 x 131k), no overflow. Card B runs LFM3-Omni (speech) and card C the XYZ voice brain (:8088), and neither belongs
in the pool. Workers and overflow come from POOL_WORKERS / POOL_OVERFLOW ("card:port,card:port"; empty = none),
so a future layout only changes llm-pool.service.

2026-10-22 to 2026-11-01 the pool spread sub-agents over B :8082 and C :8083 with card A as overflow; the routing
below still handles several workers when they come back:

Routing:
- Sticky per conversation. The key is a hash of the first two messages (system prompt + task), which stay
  the same on every turn of one sub-agent, so a sub-agent keeps its card and its prompt cache. Switching
  cards makes the new card re-read the whole conversation (hermes-lanes README).
- A new conversation goes to the worker card with the fewest requests in flight through this pool; when both
  are busy, to card A if its /metrics shows fewer than A_MAX_BUSY requests processing; else to the less
  busy worker card, where llama-server queues it.
- A card that refuses the connection is skipped for 30 s and its conversations move.
- GET requests (/v1/models, /props, /health) go to the first worker card that answers, so hermes-lanes'
  probe sees the model and its context size.

The Authorization header is passed through unchanged: callers use their own GPU-HOST key.
Source: pve:/root/fleet-standard/gpu/server/llm-pool.py. Deploy only from there.
"""
import hashlib, http.client, json, os, sys, threading, time, urllib.request
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN = int(os.environ.get("POOL_PORT", "8085"))
def _cards(spec):
    return [(c.split(":")[0], int(c.split(":")[1])) for c in spec.split(",") if c.strip()]

WORKERS = _cards(os.environ.get("POOL_WORKERS", "a:8080"))
OVERFLOW = (_cards(os.environ.get("POOL_OVERFLOW", "")) or [None])[0]
ALL = WORKERS + ([OVERFLOW] if OVERFLOW and OVERFLOW not in WORKERS else [])
A_MAX_BUSY = int(os.environ.get("POOL_A_MAX_BUSY", "3"))   # leave card A a slot for the main chats
DOWN_S = 30
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-connection", "content-length"}

lock = threading.Lock()
inflight = {name: 0 for name, _ in ALL}
down_until = {name: 0.0 for name in inflight}
sticky = OrderedDict()            # key -> card name, LRU
PORTS = dict(ALL)


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def a_busy(auth):
    """Requests processing on card A (all boxes), from llama-server /metrics; 99 when unknown."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{(OVERFLOW or WORKERS[0])[1]}/metrics", headers={"Authorization": auth} if auth else {})
        with urllib.request.urlopen(req, timeout=1) as r:
            for line in r.read().decode().splitlines():
                if line.startswith("llamacpp:requests_processing"):
                    return int(float(line.split()[-1]))
    except Exception:
        pass
    return 99


def conv_key(body):
    try:
        msgs = json.loads(body).get("messages") or []
    except ValueError:
        return None
    if not msgs:
        return None
    return hashlib.sha256(json.dumps(msgs[:2], sort_keys=True).encode()).hexdigest()


def choose(key, auth, exclude=()):
    now = time.time()
    with lock:
        up = [n for n, _ in WORKERS if down_until[n] <= now and n not in exclude]
        card = sticky.get(key) if key else None
        if card and card not in exclude and down_until[card] <= now:
            sticky.move_to_end(key)
            return card
        idle = [n for n in up if inflight[n] == 0]
    if idle:
        card = min(idle, key=lambda n: inflight[n])
    else:
        a = OVERFLOW[0] if OVERFLOW else None
        if a and a not in exclude and down_until[a] <= now and a_busy(auth) < A_MAX_BUSY:
            card = a
        elif up:
            card = min(up, key=lambda n: inflight[n])
        elif a and a not in exclude:
            card = a
        else:
            # every worker is marked down: try the least recently failed one rather than refuse outright
            rest = [n for n, _ in WORKERS if n not in exclude]
            card = min(rest, key=lambda n: down_until[n]) if rest else None
    if card and key:
        with lock:
            sticky[key] = card
            sticky.move_to_end(key)
            while len(sticky) > 1024:
                sticky.popitem(last=False)
    return card


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"     # close after each reply, so streams need no chunked re-encoding

    def log_message(self, fmt, *args):
        pass

    def relay(self, card, method, body):
        conn = http.client.HTTPConnection("127.0.0.1", PORTS[card], timeout=3600)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "host"}
        if body is not None:
            headers["Content-Length"] = str(len(body))
        conn.request(method, self.path, body=body, headers=headers)
        resp = conn.getresponse()      # raises ConnectionRefusedError etc. before anything is sent back
        self.started = True
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("X-LLM-Pool-Card", card)
        self.send_header("Connection", "close")
        self.end_headers()
        while True:
            chunk = resp.read1(65536)
            if not chunk:
                break
            self.wfile.write(chunk)
            self.wfile.flush()
        conn.close()

    def do_GET(self):
        self.started = False
        for card, _ in ALL:
            try:
                return self.relay(card, "GET", None)
            except OSError:
                if self.started:
                    return
                continue
        self.send_error(502, "no GPU-HOST card answers")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        key = conv_key(body)
        auth = self.headers.get("Authorization", "")
        tried, self.started = [], False
        while True:
            card = choose(key, auth, exclude=tried)
            if not card:
                return self.send_error(502, "no GPU-HOST card answers")
            with lock:
                inflight[card] += 1
            try:
                self.relay(card, "POST", body)
                return
            except (ConnectionRefusedError, ConnectionResetError, http.client.RemoteDisconnected, TimeoutError) as e:
                if self.started:
                    log(f"card {card} dropped the connection mid-reply ({e.__class__.__name__})")
                    return
                log(f"card {card} failed ({e.__class__.__name__}); marking down {DOWN_S}s")
                with lock:
                    down_until[card] = time.time() + DOWN_S
                tried.append(card)
            except (BrokenPipeError, ConnectionAbortedError):
                return   # the caller went away mid-stream
            finally:
                with lock:
                    inflight[card] -= 1


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", LISTEN), Handler)
    srv.daemon_threads = True
    log(f"llm-pool on :{LISTEN}: workers {WORKERS}, overflow {OVERFLOW or 'none'}" + (f" when busy < {A_MAX_BUSY}" if OVERFLOW else ""))
    srv.serve_forever()
