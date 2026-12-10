"""Find GGUF builds on Hugging Face and read their quant sizes."""
import os
import re

from . import gguf, net

HF = "https://huggingface.co"
QUANTS = ("Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "IQ4_XS", "Q3_K_M", "IQ3_M", "Q2_K")


def repo_guesses(model_id):
    author, name = model_id.split("/", 1)
    return [f"mradermacher/{name}-GGUF", f"mradermacher/{name}-i1-GGUF",
            f"bartowski/{author}_{name}-GGUF", f"bartowski/{name}-GGUF",
            f"{author}/{name}-GGUF", f"unsloth/{name}-GGUF",
            f"lmstudio-community/{name}-GGUF", f"ggml-org/{name}-GGUF"]


def tree(repo):
    try:
        return net.get_json(f"{HF}/api/models/{repo}/tree/main", retries=1)
    except Exception:
        return None


def quant_of(path):
    name = os.path.basename(path)
    if "mmproj" in name.lower() or re.search(r"-\d{5}-of-\d{5}", name) or not name.endswith(".gguf"):
        return None
    for q in QUANTS:
        if re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(q), name, re.I):
            return q
    return None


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
    quants, vision = {}, False
    for f in files:
        if f.get("type") != "file":
            continue
        p = f["path"]
        if "mmproj" in p.lower() and p.endswith(".gguf") and (f.get("size") or 0) > 10_000_000:
            vision = True
        q = quant_of(p)
        if q and f.get("size") and q not in quants:
            quants[q] = {"file": p, "bytes": f["size"]}
    if "Q4_K_M" not in quants and "IQ4_XS" not in quants and "Q3_K_M" not in quants:
        return None
    return {"repo": repo, "quants": quants, "vision": vision}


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
        arch = gguf.arch_info(gguf.read_header("%s/%s/resolve/main/%s" % (HF, repo, smallest["file"])))
    except Exception:
        arch = None
    name = re.sub(r"(-i1)?-GGUF$", "", repo.split("/", 1)[1], flags=re.I)
    return {"id": repo, "name": name, "author": repo.split("/", 1)[0], "kind": "unknown",
            "params_b": None, "ugi": None, "natint": None, "writing": None, "w10": None, "score": 0,
            "thinking": False, "vision": g["vision"], "gguf_repo": repo,
            "quants": {q: g["quants"][q]["bytes"] for q in QUANTS if q in g["quants"]}, "arch": arch}
