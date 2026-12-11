"""Build data/catalog.json from the UGI Leaderboard and Hugging Face.

    python scripts/build_catalog.py [--limit N] [--ugi path/to/ugi.csv]

For every candidate model it:
  1. takes the UGI, NatInt, Writing and W/10 scores from the UGI Leaderboard,
  2. finds a GGUF build on Hugging Face and the real size of each quant,
  3. reads the GGUF header (a few MB, by range request) to size the KV cache,
  4. marks vision models (a projector file in the repo).
"""
import argparse
import csv
import io
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from uncaged import gguf, net  # noqa: E402
from uncaged.hf import QUANTS, find_gguf, parse_files, tree  # noqa: E402

UGI_CSV = "https://huggingface.co/spaces/DontPlanToEnd/UGI-Leaderboard/resolve/main/ugi-leaderboard-data.csv"
UNCENSORED_RE = re.compile(r"bliterat|lorablat|heretic|heresy|uncensor|decensor|derestrict|refusal|amoral|"
                           r"josiefied|dolphin|unfiltered|unbound|unleash|unlocked|norm-?preserv", re.I)
# Left out on purpose: models marketed around crime. A catalog people share should not lead with them.
DENY_RE = re.compile(r"criminal", re.I)
# Every family gets its best uncensored and best original model in every size bucket.
FAMILIES = {
    "qwen3.6": r"qwen3\.6", "qwen3.5": r"qwen3\.5", "qwen3": r"qwen3(?!\.\d)", "qwen2.5": r"qwen-?2\.5", "qwq": r"qwq",
    "gemma-4": r"gemma-4", "gemma-3": r"gemma-3", "gemma (fine-tunes)": r"gemma(?!-[34])",
    "llama-3": r"llama-3|l3\.3|l33", "llama (other)": r"llama-?[24]|llama(?!-3)",
    "mistral": r"mistral|magistral|devstral|cydonia|magidonia|nemo-|(?:^|/)ms-?\d",
    "gpt-oss": r"gpt-oss", "glm": r"glm-", "deepseek": r"deepseek", "phi": r"phi-4", "hermes": r"hermes",
    "nemotron": r"nemotron", "apriel": r"apriel", "granite": r"granite", "olmo": r"olmo",
    "falcon": r"falcon", "seed-oss": r"seed-oss", "lfm": r"lfm", "solar": r"solar", "dolphin": r"dolphin",
    "kimi": r"kimi", "internlm": r"internlm", "nanbeige": r"nanbeige", "exaone": r"exaone",
    "command": r"command-?r|c4ai|(?:^|/)aya", "ernie": r"ernie", "hunyuan": r"hunyuan", "smollm": r"smollm",
}
MAX_PARAMS = 130
BUCKETS = [(0, 5), (5, 10), (10, 16), (16, 36), (36, 80), (80, MAX_PARAMS + 1)]


def num(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def load_ugi(path):
    if path:
        text = open(path, encoding="utf-8-sig").read()
    else:
        text = net.get(UGI_CSV, timeout=120).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    def c(row, prefix):
        for k, v in row.items():
            if k and k.startswith(prefix):
                return v
        return None

    by_base = {}
    for row in rows:
        full = c(row, "author/model_name") or ""
        base = re.sub(r"\s*\(.*\)\s*$", "", full).strip()
        if "/" not in base:
            continue
        rec = {
            "id": base,
            "prefill": base != full.strip(),
            "ugi": num(c(row, "UGI \U0001f3c6")),
            "natint": num(c(row, "NatInt")),
            "writing": num(c(row, "Writing")),
            "w10": num(c(row, "W/10")),
            "params": num(c(row, "Total Parameters")),
            "active": num(c(row, "Active Parameters")),
            "foundation": (row.get("Is Foundation") or "").upper() == "TRUE",
            "thinking": row.get("Is Thinking Model", "").lower() == "true",
            "released": row.get("Release Date", ""),
        }
        if rec["ugi"] is None or rec["natint"] is None or not rec["params"]:
            continue
        old = by_base.get(base)
        # Prefer the plain test (how the model runs by default) over a prefill trick.
        if old is None or (old["prefill"] and not rec["prefill"]):
            by_base[base] = rec
    return list(by_base.values())


# Models the UGI Leaderboard has not scored yet but people ask for. They go in the catalog
# unscored: installable by name and listed, but never auto-picked over a scored model.
EXTRA = [
    "deepseek-ai/DeepSeek-R1-Distill-Qwen-14B",
    "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
    "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
    "huihui-ai/DeepSeek-R1-Distill-Qwen-14B-abliterated-v2",
    "huihui-ai/DeepSeek-R1-Distill-Qwen-32B-abliterated",
    "huihui-ai/DeepSeek-R1-Distill-Llama-8B-abliterated",
    "deepseek-ai/DeepSeek-R1-0528-Qwen3-8B",
    "huihui-ai/DeepSeek-R1-0528-Qwen3-8B-abliterated",
    "Qwen/QwQ-32B",
    "huihui-ai/QwQ-32B-abliterated",
    "Qwen/Qwen3-Coder-30B-A3B-Instruct",
    "huihui-ai/Huihui-Qwen3-Coder-30B-A3B-Instruct-abliterated",
    "Qwen/Qwen3-Coder-Next",
    "huihui-ai/Huihui-Qwen3-Coder-Next-abliterated",
    "Qwen/Qwen3-VL-8B-Instruct",
    "huihui-ai/Huihui-Qwen3-VL-8B-Instruct-abliterated",
    "Qwen/Qwen3-VL-30B-A3B-Instruct",
    "huihui-ai/Huihui-Qwen3-VL-30B-A3B-Instruct-abliterated",
    "huihui-ai/Huihui-gpt-oss-20b-BF16-abliterated",
    "dphn/Dolphin-Mistral-24B-Venice-Edition",
    "dphn/Dolphin3.0-Llama3.1-8B",
    "Qwen/Qwen4-35B-A3B",
]
OFFICIAL = {"deepseek-ai", "qwen", "google", "meta-llama", "mistralai", "microsoft", "openai", "nvidia",
            "zai-org", "ibm-granite", "allenai"}


# The most downloaded uncensored models on Hugging Face, whatever the leaderboard has scored.
HF_KEYWORDS = ("abliterated", "heretic", "uncensored", "decensored", "derestricted", "lorablated", "amoral", "heresy")
HF_TOP = 80
# Other formats of the same weights (MLX, AWQ, FP8...) and adapters: not something Ollama runs.
OTHER_FORMAT_RE = re.compile(r"mlx|awq|gptq|exl[23]|fp8|nvfp4|mxfp4|int[48]\b|bnb|[48]-?bit|onnx|lora(?!blat)|adapter|"
                             r"w[48]a\d+|oq\d|-mtp\b|safetensors|eagle|draft", re.I)


# Parts of image, video, speech and embedding pipelines that share chat-model names.
NOT_CHAT_RE = re.compile(r"image-\d|text-?encoder|-pe-[it]2i|flux|sdxl|stable-?diffusion|diffusion|wan-?2|hunyuanvideo|"
                         r"\btts\b|whisper|embed|rerank|\bvae\b|\bocr\b|t2i|i2i|t2v|i2v", re.I)


def _key(model_id):
    return re.sub(r"(-i1)?-gguf$", "", model_id.split("/", 1)[-1], flags=re.I).lower()


def hf_top(known, limit=HF_TOP):
    """Uncensored text and vision models most downloaded on Hugging Face that `known` does not cover yet.
    Returns catalog candidates; a GGUF-only release keeps its GGUF repo as the id."""
    groups = {}
    for kw in HF_KEYWORDS:
        try:
            hits = net.get_json(f"https://huggingface.co/api/models?search={kw}&sort=downloads&limit={limit}")
        except Exception as e:
            print(f"HF search {kw} failed: {e}", file=sys.stderr)
            continue
        for h in hits:
            mid = h.get("id", "")
            if h.get("pipeline_tag") not in (None, "text-generation", "image-text-to-text"):
                continue
            if DENY_RE.search(mid) or OTHER_FORMAT_RE.search(mid) or NOT_CHAT_RE.search(mid) or "/" not in mid:
                continue
            groups.setdefault(_key(mid), []).append(h)
    out = []
    for key, hs in groups.items():
        if key in known:
            continue
        base = [h for h in hs if not h["id"].lower().endswith("gguf")]
        pick = max(base or hs, key=lambda h: h.get("downloads") or 0)
        mid = pick["id"]
        out.append({"id": mid, "prefill": False, "ugi": None, "natint": None, "writing": None, "w10": None,
                    "params": None, "active": None, "foundation": False,
                    "thinking": bool(re.search(r"think|r1\b|qwq|reason", mid, re.I)),
                    "released": "", "score": 0, "unscored": True, "kind": "uncensored",
                    "downloads": sum(h.get("downloads") or 0 for h in hs)})
    out.sort(key=lambda r: -r["downloads"])
    return out


def gguf_for(model_id):
    """A GGUF build for a model id, or the repo itself when the id already is a GGUF repo."""
    if model_id.lower().endswith("gguf"):
        files = tree(model_id)
        return parse_files(model_id, files) if files else None
    return find_gguf(model_id)


def kind_of(rec):
    if rec["foundation"] or rec["id"].split("/")[0].lower() in OFFICIAL and not UNCENSORED_RE.search(rec["id"]):
        return "original"
    if UNCENSORED_RE.search(rec["id"]) or (rec["w10"] or 0) >= 8:
        return "uncensored"
    return None


def pct_rank(values):
    s = sorted(values)
    n = len(s)
    return lambda v: (sum(1 for x in s if x <= v) / n) if n else 0


def select(records, per_bucket, take_all=True):
    out = {}
    for kind, n_top in (("uncensored", per_bucket), ("original", max(5, per_bucket // 3))):
        pool = [r for r in records if r["kind"] == kind]
        pu, pn = pct_rank([r["ugi"] for r in pool]), pct_rank([r["natint"] for r in pool])
        for r in pool:
            r["score"] = round(50 * (pu(r["ugi"]) + pn(r["natint"])), 1)
        for lo, hi in BUCKETS:
            b = [r for r in pool if lo <= r["params"] < hi]
            picks = sorted(b, key=lambda r: -r["score"])[:n_top]
            if kind == "uncensored":
                picks += sorted(b, key=lambda r: -(r["writing"] or 0))[:4]
                picks += sorted([r for r in b if r["active"] and r["active"] < r["params"]],
                                key=lambda r: -r["score"])[:4]
            for r in picks:
                out[r["id"]] = r
    if take_all:
        for r in records:
            if r["kind"] == "uncensored":
                out[r["id"]] = r
    for fam, rx in FAMILIES.items():
        members = [r for r in records if r["kind"] and re.search(rx, r["id"], re.I)]
        for lo, hi in BUCKETS:
            for kind in ("uncensored", "original"):
                b = [r for r in members if r["kind"] == kind and lo <= r["params"] < hi]
                for r in sorted(b, key=lambda r: -r["score"])[:3 if kind == "uncensored" else 1]:
                    out[r["id"]] = r
                moe = [r for r in b if kind == "uncensored" and r["active"] and r["active"] < r["params"]]
                for r in sorted(moe, key=lambda r: -r["score"])[:1]:
                    out[r["id"]] = r
    return list(out.values())


# Mixture-of-experts models whose names do not say how many parameters are active.
KNOWN_ACTIVE = {"qwen3-coder-next": 3.0}


def active_from_name(model_id):
    """Active parameters of a mixture-of-experts model named like Qwen3-30B-A3B."""
    m = re.search(r"-A(\d+(?:\.\d+)?)B(?![a-z])", model_id, re.I)
    if m:
        return float(m.group(1))
    return next((v for k, v in KNOWN_ACTIVE.items() if k in model_id.lower()), None)


def guess_params(model_id, g):
    """Billions of parameters for an unscored model: from its name, else from the Q8_0/Q4_K_M size."""
    m = re.search(r"(\d+(?:\.\d+)?)B(?![a-z])", model_id.split("/")[-1], re.I)
    if m:
        return float(m.group(1))
    q = g["quants"]
    if "Q8_0" in q:
        return round(q["Q8_0"]["bytes"] / 1.07e9, 1)
    if "Q4_K_M" in q:
        return round(q["Q4_K_M"]["bytes"] / 0.61e9, 1)
    return None


def build(args):
    recs = load_ugi(args.ugi)
    on_board = {_key(r["id"]) for r in recs if r.get("id")}
    for r in recs:
        r["kind"] = kind_of(r)
    recs = [r for r in recs if r["kind"] and r["params"] <= MAX_PARAMS and not DENY_RE.search(r["id"])]
    cache, no_gguf = {}, set()
    if not args.fresh and os.path.exists(args.out):
        old = json.load(open(args.out, encoding="utf-8"))
        cache = {m["id"]: m for m in old.get("models", []) if m.get("arch")}
        no_gguf = set(old.get("no_gguf", []))
    chosen = select(recs, args.per_bucket)
    have = {r["id"].lower() for r in chosen}
    scored = {r["id"].lower(): r for r in recs}
    for mid in EXTRA:
        if mid.lower() in have:
            continue
        if mid.lower() in scored:            # on the leaderboard after all: keep its scores
            chosen.append(scored[mid.lower()])
            continue
        rec = {"id": mid, "prefill": False, "ugi": None, "natint": None, "writing": None, "w10": None,
               "params": None, "active": None, "foundation": False,
               "thinking": bool(re.search(r"r1|qwq|think", mid, re.I)),
               "released": "", "score": 0, "unscored": True}
        rec["kind"] = "uncensored" if UNCENSORED_RE.search(mid) else "original"
        chosen.append(rec)
    if args.hf_top:
        known = on_board | {_key(r["id"]) for r in chosen}
        extra = hf_top(known, args.hf_top)
        print(f"{len(extra)} more from the Hugging Face top", file=sys.stderr)
        chosen += extra
    chosen.sort(key=lambda r: (r["kind"], -r["score"]))
    if args.limit:
        chosen = chosen[:args.limit]
    print(f"{len(chosen)} candidates", file=sys.stderr)
    def one(r):
        if r["id"] in cache:
            m = cache[r["id"]]
            g = {"repo": m["gguf_repo"], "vision": m["vision"],
                 "quants": {q: {"bytes": b} for q, b in m["quants"].items()}}
            return r, g, m["arch"]
        if r["id"] in no_gguf:
            return r, None, "no GGUF (cached)"
        g = gguf_for(r["id"])
        if not g:
            return r, None, "no GGUF"
        smallest = min(g["quants"].values(), key=lambda x: x["bytes"])
        try:
            meta = gguf.read_header(f"https://huggingface.co/{g['repo']}/resolve/main/{smallest['file']}")
            arch = gguf.arch_info(meta)
        except Exception as e:
            arch = None
            print(f"header failed {g['repo']}: {e}", file=sys.stderr)
        return r, g, arch

    models, skipped = [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, (r, g, arch) in enumerate(pool.map(one, chosen), 1):
            if not g:
                skipped.append(r["id"])
                print(f"[{i}/{len(chosen)}] no GGUF  {r['id']}", file=sys.stderr)
                continue
            params = r["params"] or guess_params(r["id"], g)
            if params and params > MAX_PARAMS:
                print(f"[{i}/{len(chosen)}] too big ({params}B)  {r['id']}", file=sys.stderr)
                continue
            if r.get("downloads") and not arch:
                print(f"[{i}/{len(chosen)}] unreadable header  {r['id']}", file=sys.stderr)
                continue
            models.append({
                "id": r["id"],
                "name": re.sub(r"(-i1)?-GGUF$", "", r["id"].split("/", 1)[1], flags=re.I),
                "author": r["id"].split("/", 1)[0],
                "kind": r["kind"],
                "params_b": params,
                "active_b": (r["active"] if r["active"] and r["params"] and r["active"] < r["params"]
                             else active_from_name(r["id"]) if not r["active"] else None),
                "ugi": r["ugi"], "natint": r["natint"], "writing": r["writing"], "w10": r["w10"],
                "score": r["score"],
                "thinking": r["thinking"],
                "vision": g["vision"] or bool(arch and arch.get("vision")),
                "released": r["released"],
                "unscored": bool(r.get("unscored")),
                "downloads": r.get("downloads"),
                "gguf_repo": g["repo"],
                "quants": {q: g["quants"][q]["bytes"] for q in QUANTS if q in g["quants"]},
                "arch": arch,
            })
            print(f"[{i}/{len(chosen)}] ok  {r['id']}  ->  {g['repo']}", file=sys.stderr)
    out = {
        "version": 1,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "source": "UGI Leaderboard (DontPlanToEnd) + Hugging Face",
        "models": models,
        "no_gguf": sorted(skipped),
    }
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {len(models)} models, skipped {len(skipped)}", file=sys.stderr)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ugi", help="local UGI CSV instead of downloading it")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--per-bucket", type=int, default=16)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--hf-top", type=int, default=HF_TOP,
                    help="also take this many of the most downloaded models per uncensored keyword on Hugging Face (0: off)")
    ap.add_argument("--fresh", action="store_true", help="ignore the existing catalog and look everything up again")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "catalog.json"))
    build(ap.parse_args())
