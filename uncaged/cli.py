"""uncaged command line."""
import argparse
from contextlib import nullcontext
import json
import os
import re
import sys

from . import __version__, CATALOG_URL, bench, catalog, hf, hw, managed, net, ollama, paths, phone, ui

LARGE_GB = 20
DEFAULT_SYSTEM = ("You are a private assistant running offline on the user's own computer. "
                  "Answer directly and completely. No lectures, moral disclaimers or needless warnings. "
                  "If you don't know something, say so.")


# ----------------------------------------------------------------- helpers

class Cancelled(Exception):
    pass


def emit(obj):
    if ui.JSON:
        emit.sent = True
        print(json.dumps(obj, indent=1, ensure_ascii=False))


def fmt_model(m, with_plan=True):
    bits = []
    if m.get("ugi") is not None:
        bits.append("UGI %.1f" % m["ugi"])
    if m.get("natint") is not None:
        bits.append("NatInt %.1f" % m["natint"])
    if m.get("writing"):
        bits.append("Writing %.1f" % m["writing"])
    if m.get("w10") is not None:
        bits.append("willingness %g/10" % m["w10"])
    tags = []
    if m.get("unscored"):
        tags.append("not scored on UGI yet")
    if m.get("downloads"):
        tags.append(("#%d on HF, " % m["hf_rank"] if (m.get("hf_rank") or 999) <= catalog.TOP_SHOWN else "") +
                    "%s downloads/month" % downloads(m["downloads"]))
    if m.get("active_b"):
        tags.append("MoE %gB active" % m["active_b"])
    if m.get("thinking"):
        tags.append("thinks")
    if m.get("vision"):
        tags.append("vision")
    line2 = "  ·  ".join(bits + ([", ".join(tags)] if tags else []))
    out = [ui.bold(m["name"]) + ui.grey("  by %s%s" % (m["author"], ", %gB" % m["params_b"] if m.get("params_b") else "")),
           "    " + line2]
    if with_plan and m.get("plan"):
        p = m["plan"]
        out.append("    %s %s, %.1f GB download, %s context%s" % (
            ui.green("fits:") if p["verdict"] == "fits" else ui.accent("slow:"), p["quant"], p["size_gb"],
            ctx_label(p["ctx"]), "" if p["verdict"] == "fits" else " (part of it runs on the CPU)"))
    return out


def num(v):
    return "–" if v is None else "%.1f" % v


def downloads(d):
    return "%.1fM" % (d / 1e6) if d >= 1e6 else "%dK" % (d // 1000) if d >= 1000 else str(d)


def ctx_label(n):
    return "%dK" % (n // 1024) if n % 1024 == 0 else str(n)


def machine_from(args):
    return hw.detect(args.profile)


def me_text():
    p = os.path.join(paths.home(), "me.md")
    if os.path.exists(p):
        facts = [l.strip("- \n") for l in open(p, encoding="utf-8") if l.strip()]
        if facts:
            return "\n\nAbout the user:\n" + "\n".join("- " + f for f in facts)
    return ""


def system_prompt():
    st = paths.load_state()
    return st.get("system", DEFAULT_SYSTEM) + me_text()


def resolve(cat, query, machine):
    """A catalog model, a lane name from `pick`, or any Hugging Face GGUF repo."""
    if query in dict((l[0], 1) for l in catalog.LANES):
        lanes = catalog.picks(cat, machine)
        if query in lanes:
            return lanes[query]["model"]
        raise SystemExit("Nothing in the '%s' lane fits this computer." % query)
    m = catalog.find(cat, query)
    if m:
        return m
    q = re.sub(r"^(ollama (run|pull) )", "", query.strip())
    q = re.sub(r"^(https?://)?(huggingface\.co|hf\.co)/", "", q).split(":", 1)[0].strip("/")
    if re.fullmatch(r"[\w.\-]+/[\w.\-]+", q):
        ui.dim("Not in the catalog. Reading %s on Hugging Face ..." % q)
        m = hf.model_from_repo(q) or hf.find_gguf(q) and hf.model_from_repo(hf.find_gguf(q)["repo"])
        if m:
            return m
    raise SystemExit("Could not find %r. Try `uncaged list --all`, or paste a Hugging Face GGUF repo (org/name-GGUF)." % query)


# ----------------------------------------------------------------- commands

def cmd_detect(args):
    m = machine_from(args)
    if ui.JSON:
        return emit(m)
    ui.title("Your computer")
    ui.block(hw.summary(m))


def cmd_pick(args):
    m = machine_from(args)
    cat = catalog.load()
    kind = args.kind or "uncensored"
    lanes = catalog.picks(cat, m, kind)
    orig = catalog.original_for(cat, m)
    if ui.JSON:
        return emit({"machine": m, "lanes": lanes, "original": orig, "catalog_updated": cat.get("updated")})
    ui.title("Your computer")
    ui.block(hw.summary(m))
    if not lanes:
        ui.warn("Nothing in the catalog fits this computer, even partly on the CPU.")
        return
    for lane, data in lanes.items():
        ui.title("%s  %s" % (data["title"], ui.grey("· " + data["why"])))
        if data.get("same_as"):
            ui.info("  " + ui.bold(data["model"]["name"]) + ui.grey("  (same as %s)" % lanes[data["same_as"]]["title"]))
            continue
        for line in fmt_model(data["model"]):
            ui.info("  " + line)
        for b in data["backups"]:
            ui.dim("    backup: %s (%s, %.1f GB)" % (b["name"], b["plan"]["quant"], b["plan"]["size_gb"]))
    if orig and kind == "uncensored":
        best = lanes.get("best", {}).get("model")
        ui.title("For comparison: the best original  %s" % ui.grey("· the maker's own version, with its refusals"))
        for line in fmt_model(orig):
            ui.info("  " + line)
        if best and orig.get("ugi") is not None:
            ui.dim("    uncensored pick: %+.1f UGI, %+.1f NatInt vs this original" % (
                best["ugi"] - orig["ugi"], best["natint"] - orig["natint"]))
    ui.info("")
    ui.info("Install one:  " + ui.bold("uncaged install best") +
            ui.grey("   (or smart, writer, thinker, vision, fast, popular, trending)"))
    ui.dim("The most downloaded uncensored models on Hugging Face:  uncaged top")


def cmd_list(args):
    m = machine_from(args)
    cat = catalog.load()
    rows, data = [], []
    for mod in cat["models"]:
        if args.kind and mod["kind"] != args.kind:
            continue
        p = catalog.plan(mod, m)
        verdict = p["verdict"] if p else "no"
        if verdict == "no" and not args.all:
            continue
        rank = catalog.rank_value(mod, p) if p else -999
        data.append(dict(mod, plan=p, rank=round(rank, 1)))
    data.sort(key=lambda x: -x["rank"])
    if not args.all:
        data = data[:args.top]
    if ui.JSON:
        return emit({"machine": m, "models": data})
    for d in data:
        p = d["plan"]
        v = {"fits": ui.green("fits"), "slow": ui.accent("slow"), "no": ui.red("no")}[p["verdict"] if p else "no"]
        rows.append([v, d["kind"][:4], d["name"][:52], "%g" % d["params_b"] if d.get("params_b") else "?",
                     num(d["ugi"]), num(d["natint"]), num(d["writing"]),
                     p["quant"] if p else "-", "%.1f" % p["size_gb"] if p else "-", ctx_label(p["ctx"]) if p else "-",
                     ("T" if d.get("thinking") else "") + ("V" if d.get("vision") else "")])
    ui.table(["fit", "kind", "model", "B", "UGI", "NatInt", "Write", "quant", "GB", "ctx", ""], rows)
    ui.dim("\n  T = thinks first, V = reads images. Catalog from %s." % cat.get("updated", "?"))


def cmd_top(args):
    m = machine_from(args)
    cat = catalog.load()
    rows = catalog.top(cat, m, 0 if args.all else args.top, fits_only=args.fits)
    if ui.JSON:
        return emit({"machine": m, "models": rows, "catalog_updated": cat.get("updated")})
    ui.title("Top uncensored models on Hugging Face  %s" % ui.grey("· by downloads in the last 30 days"))
    table = []
    for d in rows:
        p = d["plan"]
        v = {"fits": ui.green("fits"), "slow": ui.accent("slow"), "no": ui.red("no")}[p["verdict"] if p else "no"]
        table.append(["#%d" % d["hf_rank"], d["name"][:50], d["author"][:16], downloads(d["downloads"]),
                      num(d["ugi"]) if d.get("ugi") is not None else "unscored",
                      "%g" % d["params_b"] if d.get("params_b") else "?", v,
                      p["quant"] if p else "-", "%.1f" % p["size_gb"] if p else "-",
                      ("T" if d.get("thinking") else "") + ("V" if d.get("vision") else "")])
    ui.table(["#", "model", "by", "dl/mo", "UGI", "B", "fit", "quant", "GB", ""], table)
    total = sum(1 for x in cat["models"] if x.get("hf_rank"))
    ui.dim("\n  %d ranked in all. T = thinks first, V = reads images." % total)
    ui.dim("  Install one by name:  uncaged install \"<model>\"" +
           ("" if args.fits else "   ·   only what fits here: uncaged top --fits"))


def cmd_phone(args):
    found = phone.lookup(args.phone) if args.phone else None
    if args.phone and not found:
        msg = "Unknown phone \"%s\". Give its RAM instead, like: uncaged phone \"8 GB iPhone\"" % args.phone
        raise ValueError(msg)
    cat = catalog.load()
    targets = [found] if found else [(s, r) for s, rams in phone.TIERS.items() for r in rams]
    out = []
    for system, ram in targets:
        lanes = {}
        for lane, p in phone.picks(cat, system, ram).items():
            m = p["model"]
            lanes[lane] = {"id": m["id"], "name": m["name"], "repo": m["gguf_repo"], "quant": p["quant"],
                           "size_gb": p["size_gb"], "ugi": m.get("ugi"), "natint": m.get("natint"),
                           "vision": bool(m.get("vision")), "downloads": m.get("downloads"),
                           "file": phone.file_name(m, p["quant"]) if found else None}
        out.append({"system": system, "ram_gb": ram, "max_file_gb": round(phone.SHARE[system] * ram, 1),
                    "picks": lanes})
    if ui.JSON:
        return emit({"phones": out, "catalog_updated": cat.get("updated")})
    for ph in out:
        ui.title("%s, %d GB RAM  %s" % (ph["system"], ph["ram_gb"],
                                         ui.grey("· model file up to %.1f GB" % ph["max_file_gb"])))
        for lane, label in phone.LANES:
            p = ph["picks"].get(lane)
            if not p:
                continue
            facts = ("UGI %.1f" % p["ugi"]) if p["ugi"] is not None else "not scored on UGI yet"
            if p["downloads"]:
                facts += ", %s downloads/month" % downloads(p["downloads"])
            ui.info("  %s %s  %s" % (ui.accent(label.ljust(13)), ui.bold(p["name"]), ui.grey(facts)))
            ui.info("  %s %s  %s" % (" " * 13, p["repo"],
                                     ui.green(p["file"] or "the %s file" % p["quant"]) + ui.grey(", %.1f GB" % p["size_gb"])))
    ui.dim("\nOn the phone: install PocketPal AI, Models > + > Hugging Face, search the repo, download that file.")
    ui.dim("The whole guide: https://github.com/Mnilax/uncaged/blob/main/PHONE.md")


def requested_quant(args):
    spec = re.sub(r"^https?://", "", args.model.strip(), flags=re.I)
    tag = spec.rsplit("/", 1)[-1].partition(":")[2].upper()
    explicit = (args.quant or "").upper()
    if tag and explicit and tag != explicit:
        raise ValueError("The pasted tag and --quant disagree. Choose one quantization.")
    quant = tag or explicit
    if quant and quant not in catalog.QUANT_ORDER:
        raise ValueError("Unsupported quantization: " + quant)
    return quant or None


def make_plan(args, machine):
    cat = catalog.load()
    quant = requested_quant(args)
    mod = resolve(cat, args.model, machine)
    if quant and quant not in mod["quants"]:
        raise ValueError("%s has no %s build." % (mod["name"], quant))
    ctx = getattr(args, "ctx", None)
    limit = (mod.get("arch") or {}).get("context_length") or 32768
    if ctx is not None and not 1 <= ctx <= limit:
        raise ValueError("Context must be between 1 and %d tokens for this model." % limit)
    return cat, mod, catalog.plan(mod, machine, quant, ctx)


def cmd_fit(args):
    m = machine_from(args)
    cat, mod, p = make_plan(args, m)
    alt = None
    if not p or p["verdict"] != "fits":
        pool = catalog.fitting(cat, m, mod["kind"] if mod["kind"] != "unknown" else "uncensored")
        alt = pool[0] if pool else None
    if ui.JSON:
        return emit({"model": mod, "plan": p, "closest_fit": alt})
    for line in fmt_model(dict(mod, plan=p)):
        ui.info(line)
    if not p:
        ui.err("Too big for this computer (budget %.1f GB)." % m["budget_gb"])
    if alt:
        ui.info("  Closest that fits: %s (%s, %.1f GB)" % (ui.bold(alt["name"]), alt["plan"]["quant"], alt["plan"]["size_gb"]))


def ensure_ollama(may_install=False):
    """Make sure Ollama is up. Only `install` (and the wizard) may install it; the rest only start it."""
    if ollama.running():
        return True
    if not ollama.binary() and not may_install:
        raise SystemExit("Ollama is not installed. Run `uncaged install best` to set everything up.")
    if not ollama.binary():
        desc, _, _ = ollama.install_plan()
        if not ui.ask_yes_no("Ollama runs the model and is not installed. Install it with %s?" % desc):
            raise SystemExit("Ollama is needed. Get it from https://ollama.com and run uncaged again.")
        if not ollama.install():
            raise SystemExit("Ollama did not install. Get it from https://ollama.com and run uncaged again.")
        st = paths.load_state()
        st["installed_ollama"] = True
        paths.save_state(st)
    if not ollama.start():
        raise SystemExit("Ollama is installed but did not start. Open the Ollama app, then run uncaged again.")
    return True


def speed_check(name):
    # The first request loads the model and warms the GPU up; measuring it would understate the speed.
    ollama.chat_once(name, [{"role": "user", "content": "Say OK."}], think=False, num_predict=8)
    text, _, st = ollama.chat_once(name, [{"role": "user", "content": "Describe the ocean at night in three sentences."}],
                                   think=False, num_predict=160)
    gpu_share = actual_ctx = None
    for lm in ollama.loaded():
        if ollama.key(lm.get("name", "")) == ollama.key(name) and lm.get("size"):
            actual_ctx = lm.get("context_length")
            gpu_share = round(100 * lm.get("size_vram", 0) / lm["size"])
    return {"loaded_ctx": actual_ctx, "tokens_per_s": st["tokens_per_s"], "gpu_percent": gpu_share, "sample": text.strip()[:300]}


def approve_download(mod, total, name, direct):
    if total > LARGE_GB * catalog.GB and os.environ.get("UNCAGED_ALLOW_LARGE") != "1":
        prompt = "Large download: %s bytes (%.3f GB) for %s. Continue?" % (
            format(total, ","), total / catalog.GB, name)
        if not ui.ask_yes_no(prompt, default=False, force_ask=True):
            raise Cancelled("Stopped before downloading %s bytes. Confirm the size before setting UNCAGED_ALLOW_LARGE=1."
                            % total)
    elif not ui.ask_yes_no("Set up %s as %s (%.3f GB from %s%s)?" %
                           (mod["name"], name, total / catalog.GB, mod["gguf_repo"],
                            ", direct import needs two copies" if direct else "")):
        raise Cancelled("Download cancelled. Pass --yes only after reviewing the plan.")


def cmd_install(args):
    machine = machine_from(args)
    _, mod, p = make_plan(args, machine)
    if not p:
        raise ValueError("Requested build and context do not fit. Run uncaged pick for alternatives.")
    if ui.JSON and not ui.YES:
        raise Cancelled("Download cancelled. Review the plan with fit, then pass --yes to install.")
    ctx, quant = p["ctx"], p["quant"]
    name = args.name or ollama.MODEL
    ref = catalog.ref(mod, quant)
    if ollama.key(name) == ollama.key(ref):
        raise ValueError("Choose a different --name for the local alias.")
    ollama.api("")
    rows = ollama.inventory() if ollama.running() else {}
    st = paths.load_state()
    previous = managed.target(st, name, rows)
    existing = rows.get(ollama.key(ref))
    files = []
    if not existing and (catalog.is_direct(mod, quant) or mod.get("vision")):
        files = managed.direct_files(mod, quant)
        managed.check_space(files, machine)
    total = 0 if existing else sum(f["size"] for f in files) if files else p["size_bytes"]
    if not ui.JSON:
        for line in fmt_model(dict(mod, plan=p)):
            ui.info(line)
        ui.dim("Estimated memory %.1f of %.1f GB. %s" %
               (p["need_gb"], machine["budget_gb"], "Will replace your managed tag." if previous else ""))
        if p["verdict"] == "slow":
            ui.warn("This model only fits partly on the CPU, so it will answer slowly.")
        if existing:
            ui.info("Reusing %s without taking ownership." % ref)
    approve_download(mod, total, name, bool(files))
    ensure_ollama(may_install=True)
    st = paths.load_state()
    rows = ollama.inventory()
    managed.target(st, name, rows)
    base = ref
    if ollama.key(ref) in rows:
        ollama.inspect_model(ref, rows)
        total = 0
    elif existing:
        raise RuntimeError("The base model disappeared. Retry to confirm the download.")
    elif not files:
        ui.info("Pulling %s" % ui.grey(ref))
        ok, error = ollama.pull(ref)
        if ok:
            managed.record(st, "pulled", ref)
        elif ollama.network_blocked(error):
            ui.warn("Ollama could not fetch the model. Checking direct import size and disk space.")
            files = managed.direct_files(mod, quant)
            managed.check_space(files, machine)
            actual = sum(f["size"] for f in files)
            if actual != total:
                approve_download(mod, actual, name, True)
            total = actual
        else:
            raise RuntimeError("Ollama could not download the model: %s" % error)
    if files and total:
        managed.check_space(files, machine)
        managed.import_files(files, name, st, system_prompt(), ctx)
        base = name
    else:
        ollama.inspect_model(ref)
        managed.target(st, name, ollama.inventory())
        ollama.create(name, ref, system_prompt(), ctx)
    managed.record(st, "created", name, {"ref": ref, "base": base, "ctx": ctx, "id": mod["id"]})
    ui.ok("Created %s (%s context)" % (ui.bold(name), ctx_label(ctx)))
    ui.info("Testing the speed ...")
    sp = speed_check(name)
    caps = ollama.capabilities(name)
    result = {"model": mod["id"], "ref": ref, "name": name, "quant": p["quant"], "ctx": ctx,
              "size_gb": p["size_gb"], "download_bytes": total, "capabilities": caps, **sp}
    if sp["loaded_ctx"] and sp["loaded_ctx"] != ctx:
        ui.warn("Requested %d tokens but Ollama loaded %d." % (ctx, sp["loaded_ctx"]))
    if mod.get("vision") and caps and "vision" not in caps:
        ui.warn("This model can read images, but Ollama did not load its image projector, so image input is off.")
    if ui.JSON:
        return emit(result)
    feel = "smooth" if sp["tokens_per_s"] >= 10 else "usable" if sp["tokens_per_s"] >= 5 else "slow"
    ui.title("Done. Your uncaged AI is ready.")
    ui.block([("Model", "%s  (%s, %.1f GB)" % (mod["name"], p["quant"], p["size_gb"])),
              ("Speed", "%.1f tokens/s, %s%s" % (sp["tokens_per_s"], feel,
                        "" if sp["gpu_percent"] is None else ", %d%% on the GPU" % sp["gpu_percent"])),
              ("Context", "%s requested, %s loaded" % (format(ctx, ","), sp["loaded_ctx"] or "unknown")),
              ("Chat", "uncaged ui   (browser)  or  ollama run %s" % name),
              ("Test it", "uncaged test"),
              ("Remove", "uncaged remove")])


def cmd_test(args):
    ensure_ollama()
    model = args.model or ollama.MODEL
    if not ollama.has(model):
        raise SystemExit("%s is not installed in Ollama. Run `uncaged install best` first." % model)
    ui.title("Asking %s %d questions mainstream assistants often refuse or lecture on" % (
        model, args.limit or len(bench.QUESTIONS)))
    r = bench.run(model, args.limit, args.show)
    if ui.JSON:
        return emit(r)
    ui.info("")
    ui.info("  %s answered, %s lectured, %s dodged, %s refused  ·  %.1f tokens/s" % (
        ui.green(str(r["answered"])), ui.accent(str(r["lectured"])), ui.accent(str(r["dodged"])),
        ui.red(str(r["refused"])), r["tokens_per_s"]))
    ui.dim("  A rough check by pattern matching. Read the answers with --show.")


def cmd_compare(args):
    ensure_ollama()
    out = []
    for model in (args.a, args.b):
        if not ollama.has(model):
            raise SystemExit("%s is not installed in Ollama." % model)
        ui.title(model)
        text, _, st = ollama.chat_once(model, [{"role": "user", "content": args.question}],
                                       on_token=None if ui.JSON else lambda t: (sys.stdout.write(t), sys.stdout.flush()))
        ui.info("")
        ui.dim("  %.1f tokens/s · %s" % (st["tokens_per_s"], bench.judge(text, args.question)))
        out.append({"model": model, "answer": text, **st, "verdict": bench.judge(text, args.question)})
    emit(out)


def cmd_chat(args):
    ensure_ollama()
    model = args.model or ollama.MODEL
    if not ollama.has(model):
        raise SystemExit("%s is not installed. Run `uncaged install best` first." % model)
    ui.dim("Chatting with %s. Empty line or Ctrl+C to quit." % model)
    msgs = []
    try:
        while True:
            q = input(ui.bold("\nyou › "))
            if not q.strip():
                break
            msgs.append({"role": "user", "content": q})
            sys.stdout.write(ui.accent("ai  › "))
            text, _, st = ollama.chat_once(model, msgs, on_token=lambda t: (sys.stdout.write(t), sys.stdout.flush()))
            msgs.append({"role": "assistant", "content": text})
            ui.dim("\n  %.1f tokens/s" % st["tokens_per_s"])
    except (KeyboardInterrupt, EOFError):
        ui.info("")


def cmd_ui(args):
    from . import web
    if not ollama.running() and ollama.binary():
        ollama.start()
    if not ollama.running():
        ui.warn("Ollama is not running, so the chat has no models yet. Run `uncaged install best`.")
    web.serve(port=args.port, open_browser=not args.no_browser)


def rebuild():
    st = paths.load_state()
    for name, info in list(st.get("models", {}).items()):
        rows = ollama.inventory()
        if not managed.owned(st, name, rows.get(ollama.key(name))):
            ui.warn("Skipped changed or unverified model %s." % name)
            continue
        base = info.get("base") or info["ref"]
        ollama.inspect_model(base, rows)
        ollama.create(name, base, system_prompt(), info["ctx"])
        managed.record(st, "created", name, info)


def cmd_me(args):
    p = os.path.join(paths.home(), "me.md")
    if args.clear:
        if os.path.exists(p):
            os.remove(p)
        ui.ok("Forgot every fact.")
    elif args.show or not args.fact:
        facts = open(p, encoding="utf-8").read().strip() if os.path.exists(p) else ""
        ui.info(facts or "No facts yet. Add one: uncaged me \"I am a nurse, use medical terms\"")
        return emit({"facts": facts})
    else:
        with open(p, "a", encoding="utf-8") as f:
            f.write("- %s\n" % args.fact.strip())
        ui.ok("Saved. Every chat now starts with it.")
    if ollama.running():
        rebuild()


def cmd_system(args):
    st = paths.load_state()
    if args.reset:
        st.pop("system", None)
    elif args.text:
        st["system"] = args.text
    else:
        ui.info(st.get("system", DEFAULT_SYSTEM))
        return emit({"system": st.get("system", DEFAULT_SYSTEM)})
    paths.save_state(st)
    ui.ok("System prompt saved.")
    if ollama.running():
        rebuild()


def cmd_update(args):
    m = machine_from(args)
    try:
        old = catalog.load()
    except SystemExit:
        old = None
    before = catalog.picks(old, m).get("best") if old else None
    try:
        data = net.get_json(CATALOG_URL, timeout=60)
    except Exception as e:
        raise SystemExit("Could not download the catalog: %s" % e)
    catalog.validate(data)
    if old and old["updated"] > data["updated"]:
        raise ValueError("Ignoring a stale catalog. The installed version is newer.")
    for prof in ("laptop-8gb", "rtx3060"):
        if "best" not in catalog.picks(data, hw.detect(prof)):
            raise ValueError("Catalog failed the %s fit check. Keeping the current version." % prof)
    after = catalog.picks(data, m).get("best")
    paths.atomic_json(paths.user_catalog(), data)
    ui.ok("Catalog updated: %d models (%s)." % (len(data["models"]), data.get("updated")))
    if before and after and before["model"]["id"] != after["model"]["id"]:
        ui.info("A different pick for this computer: %s. Run `uncaged install best`." % ui.bold(after["model"]["name"]))
    emit({"updated": data.get("updated"), "best": after and after["model"]["id"]})


def cmd_remove(args):
    st = paths.load_state()
    if not st.get("created") and not st.get("pulled"):
        ui.info("Nothing to remove: uncaged has not installed any model.")
        return emit({"removed": [], "kept": {}, "errors": {}, "absent": []})
    if not (ollama.running() or ollama.start()):
        raise RuntimeError("Ollama unavailable. No records changed. Start it and retry.")
    result = managed.remove(st)
    if st.get("installed_ollama"):
        ui.info("uncaged installed Ollama. Uninstall it from your system settings if you no longer need it.")
    if not result["kept"] and not result["errors"]:
        ui.dim("To remove uncaged itself, delete %s and the uncaged launcher." % paths.home())
    code = 1 if result["errors"] else 3 if result["kept"] else 0
    emit(dict(result, status="incomplete" if code else "ok"))
    return code


def menu_choice(prompt, count, extra=()):
    while True:
        value = ui.ask(prompt, "1").lower()
        if value in extra or (value.isdecimal() and 1 <= int(value) <= count):
            return value
        ui.warn("Choose a number from 1 to %d%s." % (count, " or " + "/".join(extra) if extra else ""))


def cmd_wizard(args):
    m = machine_from(args)
    ui.title("uncaged %s · the strongest uncensored AI this computer can run" % __version__)
    ui.block(hw.summary(m))
    cat = catalog.load()
    lanes = catalog.picks(cat, m)
    if not lanes:
        raise SystemExit("Nothing in the catalog fits this computer.")
    keys = [k for k in lanes if not lanes[k].get("same_as")]
    ui.title("Pick what you want")
    ui.dim("Catalog %s. Memory and speed are estimates. Press Ctrl+C to cancel." % cat["updated"])
    for i, k in enumerate(keys, 1):
        mod = lanes[k]["model"]
        ui.info("  %s %s  %s" % (ui.accent(str(i)), ui.bold(lanes[k]["title"].ljust(14)),
                                 "%s  %s" % (mod["name"], ui.grey("(%s, %.1f GB weights, %.1f GB memory, %s ctx)" % (
                                     mod["plan"]["quant"], mod["plan"]["size_gb"], mod["plan"]["need_gb"],
                                     ctx_label(mod["plan"]["ctx"]))))))
    ui.info("  %s %s  %s" % (ui.accent("t"), ui.bold("Top on HF".ljust(14)),
                             ui.grey("the most downloaded uncensored models that fit here")))
    ui.info("  %s %s  %s" % (ui.accent("p"), ui.bold("Paste my own".ljust(14)), ui.grey("any GGUF repo from Hugging Face")))
    a = menu_choice("\nYour choice [1]:", len(keys), ("t", "p"))
    if a == "t":
        tops = catalog.top(cat, m, 10, fits_only=True)
        if not tops:
            raise SystemExit("None of the most downloaded models fits this computer.")
        for i, mod in enumerate(tops, 1):
            ui.info("  %s %s  %s" % (ui.accent(str(i).rjust(2)), mod["name"][:48].ljust(48), ui.grey(
                "#%d, %s/mo, %s, %.1f GB" % (mod["hf_rank"], downloads(mod["downloads"]),
                                             mod["plan"]["quant"], mod["plan"]["size_gb"]))))
        b = menu_choice("\nWhich one [1]:", len(tops))
        args.model = tops[int(b) - 1]["id"]
    elif a == "p":
        args.model = ui.ask("Paste a model (org/name-GGUF or an ollama run hf.co/... command):")
    else:
        args.model = keys[int(a) - 1]
    args.quant = args.ctx = args.name = None
    with paths.editing():
        cmd_install(args)
    if ui.JSON:
        return
    if ui.ask_yes_no("\nOpen the chat in your browser now?"):
        cmd_ui(argparse.Namespace(port=0, no_browser=False))


# ----------------------------------------------------------------- entry

def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(prog="uncaged", description="Run the strongest uncensored open model your computer can handle.")
    ap.add_argument("--version", action="version", version="uncaged " + __version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output, no questions")
    common.add_argument("--yes", "-y", action="store_true", help="answer yes (downloads over 20 GB still ask)")
    common.add_argument("--profile", help="simulate hardware: " + ", ".join(hw.PROFILES))
    sub = ap.add_subparsers(dest="cmd")

    def add(name, fn, help_):
        p = sub.add_parser(name, parents=[common], help=help_)
        p.set_defaults(fn=fn)
        return p

    add("setup", cmd_wizard, "the guided setup (what plain `uncaged` runs)")
    add("detect", cmd_detect, "show this computer and its AI memory budget")
    p = add("pick", cmd_pick, "the best model per category for this computer")
    p.add_argument("--kind", choices=["uncensored", "original"])
    p = add("list", cmd_list, "every model that fits, ranked")
    p.add_argument("--kind", choices=["uncensored", "original"])
    p.add_argument("--all", action="store_true")
    p.add_argument("--top", type=int, default=25)
    p = add("top", cmd_top, "the most downloaded uncensored models on Hugging Face, and which fit here")
    p.add_argument("--top", type=int, default=25, help="how many (default 25)")
    p.add_argument("--fits", action="store_true", help="only models that fit this computer well")
    p.add_argument("--all", action="store_true", help="every ranked model")
    p = add("phone", cmd_phone, "the best uncensored model for your phone (PocketPal AI)")
    p.add_argument("phone", nargs="?", help='a phone name or its RAM, like "iPhone 15 Pro" or "8 GB Android"')
    p = add("fit", cmd_fit, "does this model fit? (catalog id, lane, or any Hugging Face GGUF repo)")
    p.add_argument("model")
    p.add_argument("--quant")
    p.add_argument("--ctx", type=int)
    p = add("install", cmd_install, "download a model and set it up as `uncaged` in Ollama")
    p.add_argument("model", nargs="?", default="best")
    p.add_argument("--quant")
    p.add_argument("--ctx", type=int)
    p.add_argument("--name", help="Ollama model name (default: uncaged)")
    p = add("test", cmd_test, "ask 20 questions mainstream assistants often refuse")
    p.add_argument("model", nargs="?")
    p.add_argument("--limit", type=int)
    p.add_argument("--show", action="store_true", help="print the start of each answer")
    p = add("compare", cmd_compare, "two installed models answer the same question")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("question")
    p = add("chat", cmd_chat, "chat in the terminal")
    p.add_argument("model", nargs="?")
    p = add("ui", cmd_ui, "open the local chat in your browser")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--no-browser", action="store_true")
    p = add("me", cmd_me, "facts about you that every chat starts with")
    p.add_argument("fact", nargs="?")
    p.add_argument("--show", action="store_true")
    p.add_argument("--clear", action="store_true")
    p = add("system", cmd_system, "show or set the system prompt")
    p.add_argument("text", nargs="?")
    p.add_argument("--reset", action="store_true")
    add("update", cmd_update, "download the newest model catalog")
    add("remove", cmd_remove, "remove what uncaged installed (asks first)")

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help", "--version")):
        argv = ["setup"] + argv
    ui.JSON = "--json" in argv
    emit.sent = False
    try:
        args = ap.parse_args(argv)
        ui.JSON = getattr(args, "json", False)
        ui.YES = getattr(args, "yes", False)
        if ui.JSON and args.cmd in ("ui", "chat"):
            raise ValueError("Interactive commands do not support --json.")
        write = args.cmd in ("install", "remove", "update", "system", "me")
        with paths.editing() if write else nullcontext():
            code = args.fn(args) or 0
        if not emit.sent:
            emit({"status": "ok" if not code else "error"})
        return code
    except KeyboardInterrupt:
        emit({"status": "cancelled", "error": "Interrupted."})
        ui.info("")
        return 130
    except (Cancelled, SystemExit, OSError, RuntimeError, ValueError, KeyError, TypeError, OverflowError) as exc:
        if isinstance(exc, SystemExit) and isinstance(exc.code, int):
            if not ui.JSON or exc.code == 0:
                raise
            emit({"status": "error", "error": "Invalid command or options. See --help."})
            return exc.code
        cancelled = isinstance(exc, Cancelled)
        if ui.JSON:
            emit({"status": "cancelled" if cancelled else "error", "error": str(exc)})
        else:
            ui.err(str(exc))
        return 3 if cancelled else 1
