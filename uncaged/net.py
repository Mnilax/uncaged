"""Tiny HTTP helpers on the standard library."""
import json
import os
import re
import time
import urllib.error
import urllib.request
import urllib.parse

from . import __version__

UA = "uncaged/%s" % __version__
TIMEOUT = 30
RATE_LIMIT_WAITS = 2        # the catalog build raises this


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_local = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def open_request(request, timeout=TIMEOUT):
    url = request if isinstance(request, str) else request.full_url
    if urllib.parse.urlsplit(url).hostname in {"localhost", "127.0.0.1", "::1"}:
        return _local.open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)


def _req(url, headers=None, data=None, method=None):
    h = {"User-Agent": UA}
    token = os.environ.get("HF_TOKEN")
    if token and url.startswith("https://huggingface.co/"):
        h["Authorization"] = "Bearer " + token
    h.update(headers or {})
    return urllib.request.Request(url, headers=h, data=data, method=method)


def _wait_for(e):
    """Seconds a rate-limited server asks us to wait (Retry-After, or Hugging Face's RateLimit t=)."""
    h = e.headers or {}
    for v in (h.get("Retry-After"), (re.search(r"t=(\d+)", h.get("RateLimit") or "") or [None, None])[1]):
        try:
            return min(300, max(1, int(v)))
        except (TypeError, ValueError):
            continue
    return 30


def get(url, timeout=TIMEOUT, retries=2, headers=None):
    last, waits = None, 0
    attempt = 0
    while attempt <= retries:
        try:
            with open_request(_req(url, headers), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and waits < RATE_LIMIT_WAITS:
                waits += 1                    # a rate limit is not a failure: wait as asked, then go on
                time.sleep(_wait_for(e))
                continue
            if e.code in (500, 502, 503, 504) and attempt < retries:
                time.sleep(2 * (attempt + 1))
                last = e
                attempt += 1
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if attempt < retries:
                time.sleep(1 + attempt)
            attempt += 1
    raise last


def get_json(url, **kw):
    return json.loads(get(url, **kw).decode("utf-8"))


def get_range(url, start, end):
    return get(url, headers={"Range": "bytes=%d-%d" % (start, end)})


def post_json(url, payload, timeout=TIMEOUT, method="POST"):
    data = json.dumps(payload).encode("utf-8")
    req = _req(url, {"Content-Type": "application/json"}, data, method)
    with open_request(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def post_stream(url, payload, timeout=600):
    """POST and yield one decoded JSON object per line (Ollama streaming)."""
    data = json.dumps(payload).encode("utf-8")
    req = _req(url, {"Content-Type": "application/json"}, data, "POST")
    with open_request(req, timeout=timeout) as r:
        for line in r:
            line = line.strip()
            if line:
                yield json.loads(line.decode("utf-8"))
