"""`uncaged ui`: a local chat in the browser. Serves one page and relays chats to Ollama.

It listens on 127.0.0.1 only and rejects requests whose Host or Origin is not this
server, so a web page you visit cannot talk to your model behind your back.
"""
import json
import os
import socket
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, bench, catalog, hw, managed, net, ollama, paths, ui

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "index.html")


def _free_port(preferred=8765):
    for port in (preferred, 0):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", port))
            return s.getsockname()[1]
        except OSError:
            continue
        finally:
            s.close()
    return 0


class Handler(BaseHTTPRequestHandler):
    server_version = "uncaged/" + __version__

    def log_message(self, *a):
        pass

    # --- guards
    def _allowed(self):
        port = self.server.server_address[1]
        hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port}
        if self.headers.get("Host") not in hosts:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in {"http://" + h for h in hosts}

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > 64 * 1024 * 1024:
            raise ValueError("request too large")
        body = json.loads(self.rfile.read(n) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("Expected an object")
        return body

    # --- routes
    def do_GET(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        if self.path in ("/", "/index.html"):
            with open(PAGE, "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/favicon.ico":
            return self._send(204, b"")
        if self.path == "/history.js":
            with open(os.path.join(os.path.dirname(PAGE), "history.js"), "rb") as f:
                return self._send(200, f.read(), "text/javascript; charset=utf-8")
        if self.path == "/api/info":
            return self._send(200, self._info())
        if self.path == "/api/top":
            return self._send(200, self._top())
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            return self._send(403, {"error": "forbidden"})
        if self.path == "/api/chat":
            return self._chat()
        if self.path == "/api/show":
            try:
                body = self._body()
                info = ollama.inspect_model(body.get("model"))
                return self._send(200, info)
            except (RuntimeError, OSError, ValueError) as e:
                return self._send(200, {"capabilities": [], "error": str(e)})
        return self._send(404, {"error": "not found"})

    def _info(self):
        from .cli import DEFAULT_SYSTEM, me_text
        st = paths.load_state()
        error = None
        try:
            rows = ollama.inventory()
        except (ValueError, RuntimeError, OSError) as exc:
            rows, error = {}, str(exc)
        models = sorted(row["name"] for row in rows.values() if not ollama.remote(row))
        default = next((m for m in models if m.split(":")[0] == ollama.MODEL), models[0] if models else None)
        meta = {}
        try:
            cat = catalog.load()
            refs = {ollama.key(name): info["id"] for name, info in st.get("models", {}).items()
                    if managed.owned(st, name, rows.get(ollama.key(name)))}
            for m in models:
                base = m.split(":")[0]
                cid = refs.get(ollama.key(m))
                if not cid and base.startswith("hf.co/"):
                    found = catalog.find(cat, base)
                    cid = found and found["id"]
                found = cid and catalog.find(cat, cid)
                if found:
                    meta[m] = {k: found.get(k) for k in ("name", "kind", "ugi", "natint", "writing", "thinking", "vision",
                                                         "hf_rank", "downloads")}
        except SystemExit:
            pass
        return {"version": __version__, "models": models, "default": default, "meta": meta,
                "error": error, "excluded": len(rows) - len(models),
                "system": st.get("system", DEFAULT_SYSTEM) + me_text()}

    _machine = None

    def _top(self):
        """The Hugging Face top 100 with what each model needs on this computer."""
        try:
            cat = catalog.load()
        except SystemExit as e:
            return {"error": str(e), "models": []}
        if Handler._machine is None:
            Handler._machine = hw.detect()
        state = paths.load_state()
        try:
            tags = ollama.inventory()
        except (ValueError, RuntimeError, OSError):
            tags = {}
        installed = {info.get("id") for name, info in state.get("models", {}).items()
                     if managed.owned(state, name, tags.get(ollama.key(name)))}
        keep = ("id", "name", "author", "hf_rank", "downloads", "ugi", "natint", "params_b", "active_b",
                "thinking", "vision")
        rows = []
        for m in catalog.top(cat, Handler._machine, 100):
            row = {k: m.get(k) for k in keep}
            p = m["plan"]
            row.update(verdict=p["verdict"] if p else "no", quant=p and p["quant"], size_gb=p and p["size_gb"],
                       installed=m["id"] in installed)
            rows.append(row)
        return {"models": rows, "ranked": sum(1 for m in cat["models"] if m.get("hf_rank")),
                "updated": cat.get("updated"), "budget_gb": Handler._machine.get("budget_gb")}

    def _chat(self):
        try:
            body = self._body()
        except (ValueError, json.JSONDecodeError) as e:
            return self._send(400, {"error": str(e)})
        try:
            model = ollama.inspect_model(body.get("model"))
            if body.get("digest") and body["digest"] != model["digest"]:
                raise ValueError("The selected tag changed. Refresh the model list.")
        except (ValueError, RuntimeError, OSError) as exc:
            return self._send(409, {"error": str(exc)})
        messages = body.get("messages")
        if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) for m in messages):
            return self._send(400, {"error": "Invalid conversation"})
        payload = {"model": model["name"], "messages": messages, "stream": True,
                   "keep_alive": "15m"}
        if body.get("think") is not None:
            payload["think"] = body["think"]
        if isinstance(body.get("options"), dict):
            payload["options"] = body["options"]
        req = urllib.request.Request(ollama.api("/api/chat"), data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            upstream = net.open_request(req, timeout=1800)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            try:
                msg = json.loads(msg).get("error", msg)
            except ValueError:
                pass
            return self._send(e.code, {"error": msg})
        except Exception as e:
            return self._send(502, {"error": "Ollama is not reachable: %s" % e})
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            with upstream:
                answer = []
                for line in upstream:
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    answer.append((event.get("message") or {}).get("content") or "")
                    if event.get("done"):
                        event["verdict"] = bench.judge("".join(answer), messages[-1].get("content"))
                        line = json.dumps(event).encode() + b"\n"
                    self.wfile.write(line)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass                      # the browser pressed Stop


def serve(port=0, open_browser=True):
    port = port or _free_port()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d" % httpd.server_address[1]
    ui.ok("uncaged chat is running at %s" % ui.bold(url))
    ui.dim("  Only this computer can open it. Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        ui.info("")
    finally:
        httpd.server_close()
