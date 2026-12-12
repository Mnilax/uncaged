"""Find GGUF builds on Hugging Face and read their quant sizes."""
import os
import re
from urllib.parse import quote

from . import gguf, net

HF = "https://huggingface.co"
QUANTS = ("Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "IQ4_XS", "Q3_K_M", "IQ3_M", "Q2_K")


def file_url(repo, path, revision="main"):
    """Download URL of one file in a repo (names with spaces happen)."""
    return "%s/%s/resolve/%s/%s" % (HF, repo, revision, quote(path))


def repo_guesses(model_id):
    author, name = model_id.split("/", 1)
    return [f"mradermacher/{name}-GGUF", f"mradermacher/{name}-i1-GGUF",
            f"bartowski/{author}_{name}-GGUF", f"bartowski/{name}-GGUF",
            f"{author}/{name}-GGUF", f"unsloth/{name}-GGUF",
            f"lmstudio-community/{name}-GGUF", f"ggml-org/{name}-GGUF"]


def tree(repo):
    """Every file in a repo, subfolders included."""
    try:
        return net.get_json(f"{HF}/api/models/{repo}/tree/main?recursive=true", retries=1)
    except Exception:
        return None


SPLIT_RE = re.compile(r"-(\d{5})-of-(\d{5})\.gguf$", re.I)
# Unsloth's dynamic quants are a little bigger and better than the plain ones; they fill the same slot.
ALIASES = {"Q8_K_XL": "Q8_0", "Q6_K_XL": "Q6_K", "Q5_K_XL": "Q5_K_M", "Q4_K_XL": "Q4_K_M",
           "Q3_K_XL": "Q3_K_M", "Q2_K_XL": "Q2_K"}
_NOT_WEIGHTS = re.compile(r"mmproj|lora|adapter|imatrix|draft|dflash|eagle|speculat|\bmtp\b|vocab", re.I)
# Rough bits per weight of each quant, to tell how big a model is from its file sizes.
BPW = {"Q8_0": 8.5, "Q6_K": 6.6, "Q5_K_M": 5.7, "Q4_K_M": 4.9, "IQ4_XS": 4.3, "Q3_K_M": 3.9, "IQ3_M": 3.7,
       "Q2_K": 3.2}


def params_from_sizes(sizes):
    """Billions of parameters implied by {quant: bytes}: the median of what each quant says."""
    est = sorted(b * 8 / BPW[q] / 1e9 for q, b in sizes.items() if q in BPW and b)
    return est[len(est) // 2] if est else None


def strays(sizes):
    """Quants far too small for the rest of the repo: a draft or helper model that borrowed a quant name."""
    est = {q: b * 8 / BPW[q] / 1e9 for q, b in sizes.items() if q in BPW and b}
    big = max(est.values(), default=0)
    return {q for q, e in est.items() if e < 0.25 * big}


def _quant(name):
    """(slot, exact) for a GGUF file name, or None. A split shard counts as its whole model."""
    if _NOT_WEIGHTS.search(name) or not name.lower().endswith(".gguf"):
        return None
    for q in QUANTS:
        if re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(q), name, re.I):
            return q, True
    for alias, q in ALIASES.items():
        if re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(alias), name, re.I):
            return q, False
    return None


def quant_of(path):
    """The quant of a single-file GGUF build (not a shard, not a projector), or None."""
    name = os.path.basename(path)
    if SPLIT_RE.search(name):
        return None
    got = _quant(name)
    return got[0] if got and got[1] else None


def find_gguf(model_id):
    tried = set()
    guesses = repo_guesses(model_id)
    for repo in guesses:
        tried.add(repo.lower())
        files = tree(repo)
        if files:
            got = parse_files(repo, files)
            if got:
                return got
    name = model_id.split("/", 1)[1]
    try:
        hits = net.get_json(f"{HF}/api/models?search={name}&filter=gguf&sort=downloads&limit=8")
    except Exception:
        hits = []
    for h in hits:
        repo = h.get("id", "")
        if repo.lower() in tried or not same_model(repo, name):
            continue
        files = tree(repo)
        if files:
            got = parse_files(repo, files)
            if got:
                return got
    return None


def same_model(repo, name):
    """True when a GGUF repo is a plain build of `name` (not a draft, merge or fork)."""
    base = repo.split("/", 1)[1].lower()
    base = re.sub(r"(-i1)?-gguf$", "", base)
    n = name.lower()
    return base == n or base.endswith("_" + n)


def parse_files(repo, files):
    """Quants of a GGUF repo: one build per slot, split shards joined, files in subfolders found.

    A quant whose build is a plain single file at the top of the repo installs with `ollama pull`;
    any other (split, in a subfolder, or an alias like UD-Q4_K_XL) keeps its file list in "files"
    and uncaged downloads it itself."""
    vision = False
    builds = {}                       # (folder, stem) -> {"q", "exact", "parts": {n: (path, size)}, "total"}
    for f in files:
        if f.get("type") != "file":
            continue
        p, size = f["path"], f.get("size") or 0
        if "mmproj" in p.lower() and p.endswith(".gguf") and size > 10_000_000:
            vision = True
        name = os.path.basename(p)
        got = _quant(name)
        if not got or not size:
            continue
        m = SPLIT_RE.search(name)
        stem = name[:m.start()] if m else name
        b = builds.setdefault((os.path.dirname(p), stem), {"q": got[0], "exact": got[1], "parts": {},
                                                           "total": int(m.group(2)) if m else 1})
        b["parts"][int(m.group(1)) if m else 1] = (p, size)
    quants = {}
    for (folder, _), b in builds.items():
        if len(b["parts"]) != b["total"]:
            continue                  # some shards missing
        parts = [b["parts"][n] for n in sorted(b["parts"])]
        direct = b["total"] > 1 or bool(folder) or not b["exact"]
        rank = (not b["exact"], b["total"] > 1, bool(folder))
        cur = quants.get(b["q"])
        if cur and cur["rank"] <= rank:
            continue
        quants[b["q"]] = {"file": parts[0][0], "bytes": sum(sz for _, sz in parts), "rank": rank,
                          "files": [pp for pp, _ in parts] if direct else None}
    for q in quants.values():
        del q["rank"]
    for q in strays({q: v["bytes"] for q, v in quants.items()}):
        del quants[q]
    if "Q4_K_M" not in quants and "IQ4_XS" not in quants and "Q3_K_M" not in quants:
        return None
    return {"repo": repo, "quants": quants, "vision": vision}


def direct_files(g):
    """{quant: [paths]} for the quants Ollama cannot pull by tag."""
    return {q: v["files"] for q, v in g["quants"].items() if v.get("files")}


def model_from_repo(repo):
    """A catalog-shaped entry for any GGUF repo (no scores), with its header read live."""
    files = tree(repo)
    if not files:
        return None
    g = parse_files(repo, files)
    if not g:
        return None
    smallest = min(g["quants"].values(), key=lambda x: x["bytes"])
    try:
        arch = gguf.arch_info(gguf.read_header(file_url(repo, smallest["file"])))
    except Exception:
        arch = None
    name = re.sub(r"(-i1)?-GGUF$", "", repo.split("/", 1)[1], flags=re.I)
    return {"id": repo, "name": name, "author": repo.split("/", 1)[0], "kind": "unknown",
            "params_b": None, "ugi": None, "natint": None, "writing": None, "w10": None, "score": 0,
            "thinking": False, "vision": g["vision"], "gguf_repo": repo,
            "quants": {q: g["quants"][q]["bytes"] for q in QUANTS if q in g["quants"]},
            "files": direct_files(g), "arch": arch}
