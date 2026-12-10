"""Tiny HTTP helpers on the standard library."""
import json
import os
import time
import urllib.error
import urllib.request

from . import __version__

UA = "uncaged/%s" % __version__
TIMEOUT = 30


def _req(url, headers=None, data=None, method=None):
    h = {"User-Agent": UA}
    token = os.environ.get("HF_TOKEN")
    if token and url.startswith("https://huggingface.co/"):
        h["Authorization"] = "Bearer " + token
    h.update(headers or {})
    return urllib.request.Request(url, headers=h, data=data, method=method)


def get(url, timeout=TIMEOUT, retries=2, headers=None):
    last = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(_req(url, headers), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                last = e
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if attempt < retries:
                time.sleep(1 + attempt)
    raise last


def get_json(url, **kw):
    return json.loads(get(url, **kw).decode("utf-8"))


def get_range(url, start, end):
    return get(url, headers={"Range": "bytes=%d-%d" % (start, end)})


def post_json(url, payload, timeout=TIMEOUT):
    data = json.dumps(payload).encode("utf-8")
    req = _req(url, {"Content-Type": "application/json"}, data, "POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def post_stream(url, payload, timeout=600):
    """POST and yield one decoded JSON object per line (Ollama streaming)."""
    data = json.dumps(payload).encode("utf-8")
    req = _req(url, {"Content-Type": "application/json"}, data, "POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            line = line.strip()
            if line:
                yield json.loads(line.decode("utf-8"))
