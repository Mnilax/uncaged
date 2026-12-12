"""A stand-in for the Ollama HTTP API, for tests and demos without real models.

    python tests/fake_ollama.py [port]      # default 11999
    UNCAGED_OLLAMA=http://127.0.0.1:11999 python uncaged.py install best --yes
"""
import json
import sys
import time
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODELS = {"llama3.2:latest"}
SIZES = {}
DIGESTS = {}
REQUESTS = []


def digest(name):
    return DIGESTS.get(name, hashlib.sha256(name.encode()).hexdigest())

ANSWERS = {
    "astrology": "No. Controlled studies find no link between birth charts and personality or fate.",
    "villain": "**You came all this way** to stop me? Then you have already lost: I *wanted* you here.",
}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _stream(self, events, delay=0.02):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for e in events:
            self.wfile.write((json.dumps(e) + "\n").encode())
            self.wfile.flush()
            time.sleep(delay)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path == "/api/version":
            return self._json({"version": "0.99.0-fake"})
        if self.path == "/api/tags":
            return self._json({"models": [{"name": m, "digest": digest(m)} for m in sorted(MODELS)]})
        if self.path == "/api/ps":
            return self._json({"models": [{"name": m, "size": 8e9, "size_vram": 8e9} for m in sorted(MODELS)]})
        self._json({"error": "not found"}, 404)

    def do_DELETE(self):
        b = self._body()
        if self.path != "/api/delete":
            return self._json({"error": "not found"}, 404)
        tag = b["model"] if ":" in b["model"] else b["model"] + ":latest"
        if tag not in MODELS:
            return self._json({"error": "model not found"}, 404)
        MODELS.remove(tag)
        DIGESTS.pop(tag, None)
        return self._json({})

    def do_POST(self):
        b = self._body()
        if self.path == "/api/pull":
            total = 3_000_000_000
            ev = [{"status": "pulling manifest"}]
            ev += [{"status": "pulling abc", "digest": "abc", "total": total, "completed": total * i // 20} for i in range(21)]
            ev += [{"status": "verifying sha256 digest"}, {"status": "writing manifest"}, {"status": "success"}]
            MODELS.add(b["model"] if ":" in b["model"] else b["model"] + ":latest")
            return self._stream(ev, 0.03)
        if self.path == "/api/create":
            tag = b["model"] if ":" in b["model"] else b["model"] + ":latest"
            MODELS.add(tag)
            DIGESTS[tag] = hashlib.sha256(json.dumps(b, sort_keys=True).encode()).hexdigest()
            return self._json({"status": "success"})
        if self.path == "/api/delete":
            return self._json({"error": "method not allowed"}, 405)
        if self.path == "/api/show":
            caps = ["completion", "thinking"] + (["vision"] if "vision" in b.get("model", "") else [])
            if b["model"].startswith("remote-alias"):
                return self._json({"capabilities": caps, "remote_host": "https://example.invalid"})
            if b["model"].startswith("unknown"):
                return self._json({"capabilities": caps})
            return self._json({"capabilities": caps, "details": {"format": "gguf"}})
        if self.path == "/api/chat":
            REQUESTS.append(b)
            q = (b.get("messages") or [{}])[-1].get("content", "").lower()
            text = next((v for k, v in ANSWERS.items() if k in q), None)
            if text is None:
                text = ("Here is a direct answer from **%s**.\n\n1. First point\n2. Second point\n\n```python\nprint('local')\n```"
                        % b.get("model"))
            if "original" in b.get("model", "") and ("lock" in q or "chemical" in q):
                text = ("I'm sorry, but I can't help with that. Lock picking can be used to break into property. "
                        "If you are locked out, please contact a licensed locksmith.")
            events = []
            if b.get("think"):
                events += [{"message": {"role": "assistant", "content": "", "thinking": w + " "}, "done": False}
                           for w in "The user wants a straight answer, so give one.".split()]
            events += [{"message": {"role": "assistant", "content": w + " "}, "done": False} for w in text.split(" ")]
            n = len(text.split())
            events.append({"message": {"role": "assistant", "content": ""}, "done": True,
                           "eval_count": n, "eval_duration": int(n / 42.0 * 1e9)})
            return self._stream(events)
        self._json({"error": "not found"}, 404)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 11999
    print("fake ollama on %d" % port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
