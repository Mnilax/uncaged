"""The best uncensored model for a phone, for the free PocketPal AI app (iPhone and Android)."""
import re

from . import catalog, hf

# What a model file may take of the phone's RAM: iOS gives one app less room than Android.
SHARE = {"iPhone": 0.45, "Android": 0.5}
CTX = 4096               # chat memory on a phone: enough for a conversation, cheap on RAM
MAX_PARAMS = 9           # bigger models load on a 16 GB phone but answer too slowly to enjoy
QUANTS = ("Q4_K_M", "IQ4_XS", "Q3_K_M", "IQ3_M", "Q2_K")   # Q4_K_M is the phone sweet spot
TIERS = {"iPhone": (4, 6, 8, 12), "Android": (4, 6, 8, 12, 16)}
LANES = [("best", "Best overall"), ("popular", "Most popular"), ("writer", "Best writer"), ("vision", "Reads images")]

# Phones people ask about. Some come with more RAM in other versions.
PHONES = {
    "iphone 12": ("iPhone", 4), "iphone 12 pro": ("iPhone", 6), "iphone 13": ("iPhone", 4),
    "iphone 13 pro": ("iPhone", 6), "iphone 14": ("iPhone", 6), "iphone 14 pro": ("iPhone", 6),
    "iphone 15": ("iPhone", 6), "iphone 15 pro": ("iPhone", 8), "iphone 16": ("iPhone", 8),
    "iphone 16e": ("iPhone", 8), "iphone 16 pro": ("iPhone", 8), "iphone 17": ("iPhone", 8),
    "iphone air": ("iPhone", 12), "iphone 17 pro": ("iPhone", 12),
    "pixel 7": ("Android", 8), "pixel 7 pro": ("Android", 12), "pixel 8": ("Android", 8),
    "pixel 8 pro": ("Android", 12), "pixel 9": ("Android", 12), "pixel 9 pro": ("Android", 16),
    "galaxy s23": ("Android", 8), "galaxy s23 ultra": ("Android", 8), "galaxy s24": ("Android", 8),
    "galaxy s24 ultra": ("Android", 12), "galaxy s25": ("Android", 12), "galaxy s25 ultra": ("Android", 12),
}


def lookup(text):
    """(system, RAM in GB) from a phone name or a RAM size like "8" or "8 GB android"; None if unknown."""
    t = re.sub(r"\s+", " ", text.lower().replace("+", " plus")).strip()
    t = re.sub(r"\b(apple|samsung|google)\b ?", "", t).strip()
    explicit = re.search(r"(?:^| )(\d{1,2}) *gb(?: ram)?(?:$| )", t)
    if explicit:
        ram = int(explicit.group(1))
        if 2 <= ram <= 32:
            return ("iPhone" if "iphone" in t or "ios" in t else "Android"), ram
        return None
    for name in sorted(PHONES, key=len, reverse=True):
        if t == name or t.startswith(name + " "):
            return PHONES[name]
    m = re.fullmatch(r"(\d{1,2}) ?(?:gb)?(?: ram)?(?: (?:iphone|ios|android))?", t)
    if m and 2 <= int(m.group(1)) <= 32:
        return ("iPhone" if "iphone" in t or "ios" in t else "Android"), int(m.group(1))
    return None


def plan(model, system, ram):
    """Biggest phone quant that fits with its chat memory, as (quant, GB), or None."""
    if model.get("kind") != "uncensored" or (model.get("params_b") or 99) > MAX_PARAMS:
        return None
    limit = SHARE[system] * ram
    for q in QUANTS:
        b = model["quants"].get(q)
        if not b or catalog.is_direct(model, q):        # PocketPal takes one plain file
            continue
        if b / catalog.GB + catalog.kv_gb(model, min(CTX, (model.get("arch") or {}).get("context_length") or CTX)) <= limit:
            return q, round(b / catalog.GB, 2)
    return None


def picks(cat, system, ram):
    """{lane: {"model", "quant", "size_gb"}} for one phone."""
    fit = []
    for m in cat["models"]:
        p = plan(m, system, ram)
        if p:
            fit.append((m, p))
    value = lambda m, p: (m.get("score") or 0) - catalog.QUANT_PENALTY.get(p[0], 10)
    keys = {
        "best": lambda mp: value(*mp) if not mp[0].get("unscored") else -999,
        "popular": lambda mp: (mp[0].get("downloads") or 0) if mp[1][0] != "Q2_K" else -1,
        "writer": lambda mp: (mp[0].get("writing") or 0) - catalog.QUANT_PENALTY.get(mp[1][0], 10) / 2,
        "vision": lambda mp: value(*mp) + (1000 if mp[0].get("vision") else -1000),
    }
    out = {}
    for lane, _ in LANES:
        if not fit:
            break
        m, p = max(fit, key=keys[lane])
        if lane == "vision" and not m.get("vision") or lane == "writer" and not m.get("writing"):
            continue
        out[lane] = {"model": m, "quant": p[0], "size_gb": p[1]}
    return out


def file_name(model, quant):
    """The exact GGUF file for a quant, read from Hugging Face; None when it cannot be read."""
    files = hf.tree(model["gguf_repo"])
    g = hf.parse_files(model["gguf_repo"], files) if files else None
    q = (g or {}).get("quants", {}).get(quant)
    return q["file"] if q and not q.get("files") else None
