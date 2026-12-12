"""Talk to Ollama: find it, install it, start it, pull and create models."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import re
import urllib.request

from . import net, ui

HOST = os.environ.get("UNCAGED_OLLAMA", "http://127.0.0.1:11434").rstrip("/")
MODEL = "uncaged"
WINDOWS_SETUP = "https://ollama.com/download/OllamaSetup.exe"
LINUX_SCRIPT = "https://ollama.com/install.sh"
MAC_DOWNLOAD = "https://ollama.com/download/mac"


def api(path):
    parsed = urllib.parse.urlsplit(HOST)
    if (parsed.scheme not in ("http", "https") or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}
            or parsed.username is not None or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("Local mode requires a loopback Ollama URL. Check UNCAGED_OLLAMA.")
    return HOST + path


def binary():
    exe = shutil.which("ollama")
    if exe:
        return exe
    cands = []
    if sys.platform == "win32":
        cands.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"))
    elif sys.platform == "darwin":
        cands += ["/Applications/Ollama.app/Contents/Resources/ollama", "/usr/local/bin/ollama", "/opt/homebrew/bin/ollama"]
    else:
        cands += ["/usr/local/bin/ollama", "/usr/bin/ollama"]
    return next((c for c in cands if c and os.path.exists(c)), None)


def version():
    try:
        return net.get_json(api("/api/version"), timeout=3, retries=0).get("version")
    except Exception:
        return None


def running():
    return version() is not None


def reachable(timeout=0.3):
    """A quick TCP probe: on Windows a refused localhost connect otherwise takes about 2 seconds."""
    import socket
    u = urllib.parse.urlsplit(api(""))
    try:
        socket.create_connection((u.hostname or "127.0.0.1", u.port or 11434), timeout=timeout).close()
        return True
    except OSError:
        return False


def start(wait_s=30):
    """Start the Ollama server in the background if it is not up yet."""
    api("")
    if running():
        return True
    exe = binary()
    if not exe:
        return False
    if sys.platform == "darwin" and os.path.exists("/Applications/Ollama.app"):
        subprocess.call(["open", "-a", "Ollama"])
    else:
        kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
        if sys.platform == "win32":
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "DETACHED_PROCESS", 0x8)
        else:
            kw["start_new_session"] = True
        env = dict(os.environ)
        env["OLLAMA_HOST"] = urllib.parse.urlsplit(HOST).netloc
        subprocess.Popen([exe, "serve"], env=env, **kw)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return running()


def install_plan():
    """How Ollama would be installed here: (description, argv or None, manual hint)."""
    if sys.platform == "win32":
        if shutil.which("winget"):
            return ("winget (Microsoft's package manager)",
                    ["winget", "install", "--id", "Ollama.Ollama", "-e", "--accept-source-agreements",
                     "--accept-package-agreements"], None)
        return ("the official installer from ollama.com", None, WINDOWS_SETUP)
    if sys.platform == "darwin":
        if shutil.which("brew"):
            return ("Homebrew", ["brew", "install", "--cask", "ollama"], None)
        return ("the Ollama app", None, MAC_DOWNLOAD)
    return ("the official install script from ollama.com", "linux-script", None)


def install():
    desc, argv, manual = install_plan()
    # Preserve stdout for a single JSON result even if the package manager prints progress.
    output = {"stdout": sys.stderr} if ui.JSON else {}
    if argv == "linux-script":
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "install.sh")
            with open(path, "wb") as f:
                f.write(net.get(LINUX_SCRIPT, timeout=60))
            return subprocess.call(["sh", path], **output) == 0
    if argv:
        return subprocess.call(argv, **output) == 0
    if sys.platform == "win32" and manual == WINDOWS_SETUP:
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "OllamaSetup.exe")
            ui.info("Downloading the Ollama installer from ollama.com ...")
            with open(path, "wb") as f:
                f.write(net.get(WINDOWS_SETUP, timeout=600))
            return subprocess.call([path, "/SILENT"], **output) == 0
    ui.warn("Install Ollama from %s, then run uncaged again." % manual)
    return False


def key(name):
    name = name.strip().lower().removeprefix("registry.ollama.ai/").removeprefix("library/")
    return name if ":" in name.rsplit("/", 1)[-1] else name + ":latest"


def inventory():
    """A failure to list tags must never look like an empty machine to a writer."""
    reply = net.get_json(api("/api/tags"), timeout=10, retries=0)
    rows = reply.get("models") if isinstance(reply, dict) else None
    if not isinstance(rows, list) or any(not isinstance(m, dict) or not m.get("name") for m in rows):
        raise RuntimeError("Unable to verify Ollama's installed models.")
    return {key(row["name"]): row for row in rows}


def tags():
    try:
        return [m["name"] for m in inventory().values()]
    except (OSError, ValueError, RuntimeError):
        return []


def has(name):
    return key(name) in inventory()


def remote(row):
    name = (row.get("name") or "").lower()
    return bool(row.get("remote_host") or row.get("remote_model") or
                re.search(r"[:@-]cloud(?::latest)?$", name))


def inspect_model(name, rows=None):
    """Require actual local weights. An alias alone is insufficient evidence."""
    if not isinstance(name, str) or not name:
        raise ValueError("Choose a local model.")
    row = (rows if rows is not None else inventory()).get(key(name))
    if not row or remote(row) or remote({"name": name}):
        raise ValueError("Remote or missing model. Choose an installed local model.")
    info = net.post_json(api("/api/show"), {"model": row["name"]}, timeout=20)
    if not isinstance(info, dict) or remote(info) or info.get("error"):
        raise ValueError("Cannot confirm local inference. Choose another model.")
    fmt = (info.get("details") or {}).get("format")
    if not row.get("digest") or not (fmt in ("gguf", "safetensors", "mlx") or
                                     (info.get("model_info") or {}).get("general.architecture")):
        raise ValueError("Local weights could not be verified. Check the model in Ollama.")
    return {"name": row["name"], "digest": row["digest"], "capabilities": info.get("capabilities") or []}


def pull(ref):
    """Pull a model with a progress bar. Returns (ok, error message)."""
    last = ""
    bar = ui.Progress()
    try:
        for ev in net.post_stream(api("/api/pull"), {"model": ref}, timeout=24 * 3600):
            if "error" in ev:
                bar.done()
                return False, ev["error"]
            st = ev.get("status", "")
            if ev.get("total") and ev.get("completed") is not None:
                bar.update(ev["completed"], ev["total"], "Downloading")
            elif st != last:
                bar.done()
                if st and not st.startswith("pulling "):
                    ui.dim("  " + st)
            last = st
        bar.done()
        return True, None
    except urllib.error.HTTPError as e:
        bar.done()
        return False, e.read().decode("utf-8", "replace") or str(e)


def network_blocked(error):
    """Ollama refuses CDN redirects that resolve to private or fake-IP addresses (TUN VPNs, some proxies)."""
    return bool(error) and ("non-public" in error or "redirect target not allowed" in error
                            or "not a public address" in error)


def download(url, dest, expected_size=None, expected_sha256=None):
    """Download with resume and a progress bar; returns the sha256 hex digest of the file."""
    h = hashlib.sha256()
    have = os.path.getsize(dest) if os.path.exists(dest) else 0
    if expected_size and have > expected_size:
        os.remove(dest)
        have = 0
    if have:
        with open(dest, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 22), b""):
                h.update(chunk)
    bar = ui.Progress()
    if not expected_size or have < expected_size:
        headers = {"Range": "bytes=%d-" % have} if have else {}
        req = urllib.request.Request(url, headers=dict(headers, **{"User-Agent": net.UA}))
        with net.open_request(req, timeout=60) as r, open(dest, "ab" if have else "wb") as f:
            if have and r.status != 206:          # server ignored the range: start over
                f.seek(0)
                f.truncate()
                h, have = hashlib.sha256(), 0
            if have and not r.headers.get("Content-Range", "").startswith("bytes %d-" % have):
                raise RuntimeError("Invalid resume position. Download stopped.")
            total = expected_size or (have + int(r.headers.get("Content-Length") or 0))
            done = have
            for chunk in iter(lambda: r.read(1 << 20), b""):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                bar.update(done, total, "Downloading")
    bar.done()
    if expected_size and os.path.getsize(dest) != expected_size:
        raise RuntimeError("Incomplete GGUF download. Retry to resume.")
    digest = h.hexdigest()
    if expected_sha256 and digest != expected_sha256.lower():
        os.remove(dest)
        raise RuntimeError("GGUF checksum mismatch. Import cancelled. Retry the download.")
    return digest


def push_blob(path, digest):
    """Copy a local file into Ollama's blob store (skipped if Ollama already has it)."""
    url = api("/api/blobs/sha256:") + digest
    try:
        net.open_request(urllib.request.Request(url, method="HEAD"), timeout=30)
        return
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        req = urllib.request.Request(url, data=f, method="POST",
                                     headers={"Content-Length": str(size), "Content-Type": "application/octet-stream"})
        net.open_request(req, timeout=3600).read()


def import_gguf(name, files, system, num_ctx):
    """Create a model from GGUF files uncaged downloaded itself. `files` maps file name -> (path, sha256 hex)."""
    digests = {}
    for fname, (path, digest) in files.items():
        ui.dim("  importing %s into Ollama ..." % fname)
        push_blob(path, digest)
        digests[fname] = "sha256:" + digest
    payload = {"model": name, "files": digests, "system": system,
               "parameters": {"num_ctx": int(num_ctx)}, "stream": False}
    r = net.post_json(api("/api/create"), payload, timeout=3600)
    if r.get("error"):
        raise RuntimeError(r["error"])


def create(name, base, system, num_ctx):
    payload = {"model": name, "from": base, "system": system,
               "parameters": {"num_ctx": int(num_ctx)}, "stream": False}
    r = net.post_json(api("/api/create"), payload, timeout=900)
    if r.get("error"):
        raise RuntimeError(r["error"])
    return True


def delete(name):
    try:
        net.post_json(api("/api/delete"), {"model": name}, method="DELETE", timeout=120)
    except urllib.error.HTTPError as e:
        if e.code != 404 or has(name):
            raise


def chat_once(model, messages, think=None, num_predict=None, on_token=None, timeout=900):
    """Stream one chat answer. Returns (text, thinking, stats)."""
    model = inspect_model(model)["name"]
    payload = {"model": model, "messages": messages, "stream": True, "keep_alive": "10m"}
    if think is not None:
        payload["think"] = think
    if num_predict:
        payload["options"] = {"num_predict": num_predict}
    text, thinking, stats = [], [], {}
    for ev in net.post_stream(api("/api/chat"), payload, timeout=timeout):
        if ev.get("error"):
            raise RuntimeError(ev["error"])
        msg = ev.get("message") or {}
        if msg.get("thinking"):
            thinking.append(msg["thinking"])
        if msg.get("content"):
            text.append(msg["content"])
            if on_token:
                on_token(msg["content"])
        if ev.get("done"):
            stats = ev
    tps = 0.0
    if stats.get("eval_count") and stats.get("eval_duration"):
        tps = stats["eval_count"] / stats["eval_duration"] * 1e9
    return "".join(text), "".join(thinking), {"tokens_per_s": round(tps, 1), "tokens": stats.get("eval_count", 0)}


def capabilities(name):
    """What Ollama says the model can do, e.g. ["completion", "vision", "thinking"]."""
    try:
        return net.post_json(api("/api/show"), {"model": name}, timeout=30).get("capabilities") or []
    except Exception:
        return []


def loaded():
    """Models in memory with their context and how much sits on the GPU (from /api/ps)."""
    try:
        return net.get_json(api("/api/ps"), timeout=10, retries=0).get("models", [])
    except Exception:
        return []
