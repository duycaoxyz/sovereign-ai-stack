#!/usr/bin/env python3
"""hf-proxy: llama.cpp-compatible front for a hipfire serve on GPU-HOST (2026-11-06).

hipfire answers only to the model name it serves, has no API key by default and defaults thinking on.
Fleet clients (Hermes lanes, llm-pool, voice, old configs) talk llama.cpp. This proxy sits on the public
port (8080 card A, 8082 card B) and:
  - requires an API key from LLAMA_API_KEYS in /etc/llama-server.env (comma list), except /health
  - rewrites "model" to the served alias, so any name a client sends works (as with llama.cpp)
  - defaults chat_template_kwargs.enable_thinking to false; a request can still turn it on
  - drops llama.cpp-only fields (id_slot, slot_id, cache_prompt)
  - answers GET /v1/models, /props and /metrics in llama.cpp's shape (hermes-lanes reads n_ctx from /props)
  - streams responses through unchanged

Env: LISTEN=0.0.0.0:8080 UPSTREAM=127.0.0.1:11435 SERVED=qwen3.8-27b CTX=147456 [ALIAS=...] [UPSTREAM_KIND=hipfire|llama]
UPSTREAM_KIND=llama (2026-11-21, Inkling 2 Mini on llama.cpp): the upstream is a llama-server, which answers
/health, /v1/models, /props and /metrics itself, so those are passed through instead of faked. That keeps its real
context, slot count and vision ("multimodal" capability) visible to hermes-lanes. CTX is then unused.
SERVED is the name hipfire answers to (a registry/local name, or a model file path when serving a file such as
a .mq4r directly, 2026-11-08); ALIAS is the name clients see in /v1/models and /props (default SERVED).
"""
import hmac, http.client, json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN = os.environ.get("LISTEN", "0.0.0.0:8080")
UP_HOST, UP_PORT = os.environ.get("UPSTREAM", "127.0.0.1:11435").rsplit(":", 1)
SERVED = os.environ.get("SERVED", "qwen3.8-27b")
CTX = int(os.environ.get("CTX", "147456"))
ALIAS = os.environ.get("ALIAS") or SERVED
LLAMA_UP = os.environ.get("UPSTREAM_KIND", "hipfire") == "llama"
DROP = ("id_slot", "slot_id", "cache_prompt")


def load_keys():
    keys = set()
    try:
        for line in open("/etc/llama-server.env"):
            k, _, v = line.strip().partition("=")
            if k == "LLAMA_API_KEYS" or k.startswith("LLAMA_API_KEY"):
                keys.update(x.strip().strip("'\"") for x in v.split(",") if x.strip())
    except FileNotFoundError:
        pass
    return keys


KEYS = load_keys()
if not KEYS:   # 2026-11-06 audit: never serve open because the key file is missing or empty
    raise SystemExit("hf-proxy: no LLAMA_API_KEY* in /etc/llama-server.env, refusing to start")
# 2026-11-06 audit: forward only the API llama.cpp clients use, not every hipfire path
ALLOWED = ("/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/v1/models", "/v1/tokenize", "/tokenize", "/detokenize")
inflight = 0
lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"   # close after each reply, so streams need no chunked re-encoding

    def log_message(self, fmt, *args):
        pass

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        h = self.headers.get("Authorization", "")
        tok = h[7:].strip() if h.startswith("Bearer ") else ""
        return any(hmac.compare_digest(tok, k) for k in KEYS)

    def upstream(self, method, path, body=None):
        conn = http.client.HTTPConnection(UP_HOST, int(UP_PORT), timeout=1800)
        conn.request(method, path, body=body, headers={"Content-Type": "application/json"} if body else {})
        return conn, conn.getresponse()

    def nib_health(self):
        try:
            conn, r = self.upstream("GET", "/health")
            raw = r.read()
            conn.close()
            return json.loads(raw or b"{}") if r.status == 200 else {}
        except Exception:
            return {}

    def do_GET(self):
        path = self.path.split("?")[0]
        if LLAMA_UP and path == "/health":
            return self.relay("GET", None)
        if path == "/health":
            try:
                _, r = self.upstream("GET", "/health")
                d = json.loads(r.read() or b"{}")
                ok = bool(d.get("model"))
            except Exception:
                ok = False
            return self.send_json(200 if ok else 503, {"status": "ok" if ok else "loading"})
        if not self.authed():
            return self.send_json(401, {"error": {"message": "Invalid API Key", "type": "authentication_error"}})
        if LLAMA_UP and path == "/v1/models":
            try:
                conn, r = self.upstream("GET", self.path)
                raw = r.read()
                conn.close()
                if r.status == 200:
                    d = json.loads(raw or b"{}")
                    if isinstance(d, dict) and "data" in d and "models" not in d and d["data"]:
                        item = d["data"][0]
                        mid = item.get("id") or ALIAS
                        mods = (item.get("architecture") or {}).get("input_modalities") or []
                        caps = ["completion", "multimodal"] if "image" in mods else ["completion"]
                        d["models"] = [{"name": mid, "model": mid, "capabilities": caps}]
                    return self.send_json(200, d)
                return self.send_json(r.status, {"error": {"message": raw.decode(errors="replace")[:200]}})
            except Exception as e:
                return self.send_json(502, {"error": {"message": f"upstream unreachable: {e}", "type": "server_error"}})
        if LLAMA_UP and path == "/props":
            try:
                conn, r = self.upstream("GET", self.path)
                raw = r.read()
                conn.close()
                if r.status == 200:
                    return self.send_json(200, json.loads(raw or b"{}"))
            except Exception:
                pass
            h = self.nib_health()
            if h.get("max_ctx"):
                return self.send_json(200, {
                    "default_generation_settings": {"n_ctx": int(h.get("request_max_ctx") or h["max_ctx"])},
                    "total_slots": int(h.get("max_slots") or 1),
                    "model_alias": h.get("model") or ALIAS,
                    "modalities": {"vision": bool(h.get("vision")), "audio": False},
                })
            return self.send_json(502, {"error": {"message": "upstream /props unavailable", "type": "server_error"}})
        if LLAMA_UP and path == "/metrics":
            try:
                conn, r = self.upstream("GET", self.path)
                raw = r.read()
                conn.close()
                if r.status == 200:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    return self.wfile.write(raw)
            except Exception:
                pass
            h = self.nib_health()
            proc = int(h.get("active_requests", inflight))
            q = int(h.get("queued_requests", 0))
            body = f"llamacpp:requests_processing {proc}\nllamacpp:requests_deferred {q}\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if path == "/v1/models":
            return self.send_json(200, {
                "models": [{"name": ALIAS, "model": ALIAS, "capabilities": ["completion"]}],
                "object": "list",
                "data": [{"id": ALIAS, "aliases": [ALIAS], "object": "model", "owned_by": "hipfire",
                          "meta": {"n_ctx_train": CTX}}]})
        if path == "/props":
            return self.send_json(200, {"default_generation_settings": {"n_ctx": CTX}, "total_slots": 1,
                                        "model_alias": ALIAS, "modalities": {"vision": False, "audio": False}})
        if path == "/metrics":
            body = f"llamacpp:requests_processing {inflight}\nllamacpp:requests_deferred 0\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if not path.startswith(ALLOWED):
            return self.send_json(404, {"error": {"message": "not found", "type": "not_found_error"}})
        return self.relay("GET", None)

    def do_POST(self):
        if not self.authed():
            return self.send_json(401, {"error": {"message": "Invalid API Key", "type": "authentication_error"}})
        if not self.path.split("?")[0].startswith(ALLOWED):
            return self.send_json(404, {"error": {"message": "not found", "type": "not_found_error"}})
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self.send_json(400, {"error": {"message": "invalid JSON", "type": "invalid_request_error"}})
        if isinstance(body, dict):
            body["model"] = SERVED
            for k in DROP:
                body.pop(k, None)
            if self.path.startswith("/v1/chat/completions"):
                kw = body.get("chat_template_kwargs") or {}
                re_val = body.get("reasoning_effort") or kw.get("reasoning_effort")
                re_str = str(re_val).strip().lower() if re_val is not None else ""
                if re_str in ("none", "false"):
                    if "reasoning_effort" in body:
                        body["reasoning_effort"] = "off"
                    if "reasoning_effort" in kw:
                        kw["reasoning_effort"] = "off"
                    re_str = "off"
                elif re_str == "medium":
                    if "reasoning_effort" in body:
                        body["reasoning_effort"] = "low"
                    if "reasoning_effort" in kw:
                        kw["reasoning_effort"] = "low"
                    re_str = "low"
                if re_str and re_str != "off":
                    kw["enable_thinking"] = True
                else:
                    kw.setdefault("enable_thinking", False)
                    if kw.get("enable_thinking") is True and not re_str:
                        body["reasoning_effort"] = "low"
                body["chat_template_kwargs"] = kw
        return self.relay("POST", json.dumps(body).encode())

    def relay(self, method, body):
        global inflight
        with lock:
            inflight += 1
        try:
            try:
                conn, r = self.upstream(method, self.path, body)
            except Exception as e:
                return self.send_json(502, {"error": {"message": f"upstream unreachable: {e}", "type": "server_error"}})
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                    self.send_header(k, v)
            self.end_headers()
            while True:
                chunk = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
            conn.close()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with lock:
                inflight -= 1


if __name__ == "__main__":
    host, port = LISTEN.rsplit(":", 1)
    ThreadingHTTPServer((host, int(port)), Handler).serve_forever()
