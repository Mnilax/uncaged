"""The model catalog, the fit check and the picks."""
import json
import os
import re

from . import gguf, paths

GB = 1e9
OVERHEAD_GB = 1.0                     # compute buffers and runtime
MIN_CTX = 8192
CTX_STEPS = (131072, 65536, 32768, 16384, 8192)
QUANT_ORDER = ("Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "IQ4_XS", "Q3_K_M", "IQ3_M", "Q2_K")
# How much a quant costs in quality, in score points (Q4_K_M is the usual sweet spot).
QUANT_PENALTY = {"Q8_0": 0, "Q6_K": 0, "Q5_K_M": 0, "Q4_K_M": 0, "IQ4_XS": 2,
                 "Q3_K_M": 8, "IQ3_M": 9, "Q2_K": 24}
# A big quant is only worth its memory (and its slower speed) with plenty of context left over.
_MIN_CTX_FOR = {"Q8_0": 131072, "Q6_K": 65536, "Q5_K_M": 32768}

LANES = [
    ("best", "Best overall", "the strongest mix of freedom (UGI) and knowledge (NatInt)"),
    ("smart", "Smartest", "the highest NatInt: knows the most, reasons best"),
    ("writer", "Best writer", "the highest Writing score: stories, roleplay, style"),
    ("thinker", "Thinks first", "a reasoning model that thinks before it answers"),
    ("vision", "Sees images", "reads screenshots and photos"),
    ("fast", "Fastest", "small or mixture-of-experts: the quickest replies"),
    ("popular", "Most popular", "the most downloaded uncensored model on Hugging Face that runs well here"),
    ("trending", "Trending now", "the most downloaded uncensored model on Hugging Face, too new to be scored"),
]


def load(path=None):
    """The newest catalog: the one `uncaged update` saved, else the bundled one."""
    cands = [path] if path else [paths.user_catalog(), paths.bundled_catalog()]
    best = None
    for p in cands:
        if p and os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            if best is None or data.get("updated", "") > best.get("updated", ""):
                best = data
    if best is None:
        raise SystemExit("No model catalog found. Run: uncaged update")
    return annotate(best)


TOP_SHOWN = 100     # "#N on HF" is shown up to here; below it is just a download count


def annotate(cat):
    """Number the uncensored models by Hugging Face downloads: hf_rank 1 is the most downloaded."""
    ranked = sorted((m for m in cat["models"] if m["kind"] == "uncensored" and m.get("downloads")),
                    key=lambda m: -m["downloads"])
    for i, m in enumerate(ranked, 1):
        m["hf_rank"] = i
    return cat


def is_direct(model, quant):
    """True when Ollama cannot pull this build by tag (split, in a subfolder, or an alias name)."""
    return bool((model.get("files") or {}).get(quant))


def kv_gb(model, ctx):
    arch = model.get("arch")
    if arch:
        b = gguf.kv_bytes(arch, ctx)
        if b is not None:
            return b / GB
    # No header: assume a dense model with grouped-query attention (~0.12 MB per token per 7B).
    return (model.get("params_b") or 8) / 7 * 0.125e6 * ctx / GB


def plan(model, machine, quant=None):
    """Best quant and context for one model on one machine, or None if nothing fits even slowly."""
    budget, offload, disk = machine["budget_gb"], machine["offload_gb"], machine["free_disk_gb"]
    max_ctx = (model.get("arch") or {}).get("context_length") or 32768
    quants = [quant] if quant else [q for q in QUANT_ORDER if q in model["quants"]]
    for verdict, limit in (("fits", budget), ("slow", offload)):
        for q in quants:
            size = model["quants"].get(q, 0) / GB
            # uncaged downloads a direct build itself, then Ollama copies it: twice the space for a while.
            if not size or size * (2 if is_direct(model, q) else 1) + 5 > disk:
                continue
            for ctx in CTX_STEPS:
                if ctx > max_ctx and ctx != MIN_CTX:
                    continue
                need = size + OVERHEAD_GB + kv_gb(model, ctx)
                if need <= limit:
                    # A big quant is only worth it with a decent context; otherwise drop a quant.
                    if ctx < _MIN_CTX_FOR.get(q, 0):
                        break
                    return {"quant": q, "size_gb": round(size, 1), "ctx": ctx,
                            "need_gb": round(need, 1), "verdict": verdict}
            # nothing for this quant; try a smaller one
    return None


def rank_value(model, p):
    v = model.get("score") or 0
    v -= QUANT_PENALTY.get(p["quant"], 10)
    if p["verdict"] == "slow":
        v -= 25
    if p["ctx"] < 16384:
        v -= 3
    return v


def fitting(catalog, machine, kind=None, slow_ok=False):
    out = []
    for m in catalog["models"]:
        if kind and m["kind"] != kind:
            continue
        p = plan(m, machine)
        if not p or (p["verdict"] == "slow" and not slow_ok):
            continue
        out.append(dict(m, plan=p, rank=round(rank_value(m, p), 1)))
    out.sort(key=lambda x: -x["rank"])
    return out


def _lane_filter(lane):
    return {
        "best": lambda m: True,
        "smart": lambda m: True,
        "writer": lambda m: m.get("writing"),
        "thinker": lambda m: m.get("thinking"),
        "vision": lambda m: m.get("vision"),
        "fast": lambda m: (m.get("active_b") or m.get("params_b") or 99) <= 10,
        "popular": lambda m: m.get("downloads") and m["plan"]["quant"] != "Q2_K",
        "trending": lambda m: True,
    }[lane]


def _lane_key(lane):
    return {
        "best": lambda m: m["rank"],
        "smart": lambda m: (m["natint"] or 0) - QUANT_PENALTY.get(m["plan"]["quant"], 10) / 4,
        "writer": lambda m: ((m["writing"] or 0) - QUANT_PENALTY.get(m["plan"]["quant"], 10) / 4
                             - (2 if m["plan"]["ctx"] < 16384 else 0)),
        "thinker": lambda m: m["rank"],
        "vision": lambda m: m["rank"],
        "fast": lambda m: m["rank"] - 2 * (m.get("active_b") or m.get("params_b") or 0),
        "popular": lambda m: m.get("downloads") or 0,
        "trending": lambda m: m.get("downloads") or 0,
    }[lane]


# How much worse (in each lane's own units) a different model may be before a repeat wins.
DIVERSITY_MARGIN = {"best": 0, "smart": 1.5, "writer": 3, "thinker": 12, "vision": 12, "fast": 12, "popular": 0,
                    "trending": float("inf")}     # a discovery lane: always show something new


def picks(catalog, machine, kind="uncensored"):
    """One pick per lane, plus backups for the best lane. Lanes with nothing that fits are left out."""
    everything = fitting(catalog, machine, kind)
    scored = [m for m in everything if not m.get("unscored")]
    pool = scored or everything
    # New releases the leaderboard has not scored get their own lane, ranked by Hugging Face downloads.
    trending = [m for m in everything if m.get("unscored") and m.get("downloads") and m["plan"]["quant"] != "Q2_K"]
    # Keep the low end of NatInt out of "best": an uncensored model that knows nothing is not best.
    nat = sorted(m["natint"] for m in pool if m.get("natint") is not None)
    floor = nat[len(nat) // 4] if len(nat) >= 8 else 0
    result, used = {}, set()
    for lane, title, why in LANES:
        src = trending if lane == "trending" else everything if lane == "popular" else pool
        cand = [m for m in src if _lane_filter(lane)(m)]
        if lane == "best":
            smart = [m for m in cand if (m.get("natint") or 0) >= floor]
            cand = smart or cand
        if not cand:
            continue
        key = _lane_key(lane)
        cand.sort(key=key, reverse=True)
        top = cand[0]
        # Show a different model per lane when a close one exists, so every lane is its own choice.
        fresh = [m for m in cand if m["id"] not in used]
        if top["id"] in used and fresh and key(top) - key(fresh[0]) <= DIVERSITY_MARGIN[lane]:
            top = fresh[0]
        used.add(top["id"])
        result[lane] = {"title": title, "why": why, "model": top, "same_as": None,
                        "backups": [m for m in cand if m["id"] != top["id"]][:2] if lane == "best" else []}
        if top["id"] != cand[0]["id"]:
            continue
        for prev, data in result.items():
            if prev != lane and data["model"]["id"] == top["id"]:
                result[lane]["same_as"] = prev
                break
    return result


def top(catalog, machine, n=25, fits_only=False):
    """The uncensored models people download most on Hugging Face, with what each needs here."""
    out = []
    for m in sorted((m for m in catalog["models"] if m.get("hf_rank")), key=lambda m: m["hf_rank"]):
        p = plan(m, machine)
        if fits_only and (not p or p["verdict"] != "fits"):
            continue
        out.append(dict(m, plan=p))
        if n and len(out) >= n:
            break
    return out


def original_for(catalog, machine):
    pool = fitting(catalog, machine, "original")
    return pool[0] if pool else None


def find(catalog, query):
    """A catalog model by id, name or GGUF repo (case-insensitive), or None."""
    q = query.strip().lower()
    q = re.sub(r"^(ollama run |ollama pull )", "", q)
    q = re.sub(r"^(https?://)?(huggingface\.co|hf\.co)/", "", q)
    q = q.split(":", 1)[0].rstrip("/")
    for m in catalog["models"]:
        if q in (m["id"].lower(), m["name"].lower(), m["gguf_repo"].lower()):
            return m
    hits = [m for m in catalog["models"] if q in m["id"].lower()]
    return hits[0] if len(hits) == 1 else None


def ref(model, quant):
    return "hf.co/%s:%s" % (model["gguf_repo"], quant)
