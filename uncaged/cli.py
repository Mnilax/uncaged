"""uncaged command line."""
import argparse
import json
import os
import re
import sys

from . import __version__, CATALOG_URL, bench, catalog, hf, hw, net, ollama, paths, phone, ui

LARGE_GB = 20
DEFAULT_SYSTEM = ("You are a private assistant running offline on the user's own computer. "
                  "Answer directly and completely. No lectures, moral disclaimers or needless warnings. "
                  "If you don't know something, say so.")


# ----------------------------------------------------------------- helpers

def emit(obj):
    if ui.JSON:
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
    return "%dK" % (n // 1024)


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
                      num(d["ugi"]) if d.get("ugi") is not None else "new",
                      "%g" % d["params_b"] if d.get("params_b") else "?", v,
                      p["quant"] if p else "-", "%.1f" % p["size_gb"] if p else "-",
                      ("T" if d.get("thinking") else "") + ("V" if d.get("vision") else "")])
    ui.table(["#", "model", "by", "dl/mo", "UGI", "B", "fit", "quant", "GB", ""], table)
    total = sum(1 for x in cat["models"] if x.get("hf_rank"))
    ui.dim("\n  %d ranked in all. UGI \"new\" = not scored on the leaderboard yet. T = thinks first, V = reads images." % total)
    ui.dim("  Install one by name:  uncaged install \"<model>\"" +
           ("" if args.fits else "   ·   only what fits here: uncaged top --fits"))


def cmd_phone(args):
    found = phone.lookup(args.phone) if args.phone else None
    if args.phone and not found:
        msg = "Unknown phone \"%s\". Give its RAM instead, like: uncaged phone \"8 GB iPhone\"" % args.phone
        if ui.JSON:
            return emit({"error": msg})
        ui.err(msg)
        return 1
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


def cmd_fit(args):
    m = machine_from(args)
    cat = catalog.load()
    mod = resolve(cat, args.model, m)
    p = catalog.plan(mod, m, args.quant)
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
    gpu_share = None
    for lm in ollama.loaded():
        if lm.get("name", "").split(":")[0] == name and lm.get("size"):
            gpu_share = round(100 * lm.get("size_vram", 0) / lm["size"])
    return {"tokens_per_s": st["tokens_per_s"], "gpu_percent": gpu_share, "sample": text.strip()[:300]}


def install_direct(mod, quant, name, ctx):
    """Download the GGUF (every shard of a split one, and its image projector) with Python,
    then import it into Ollama."""
    files = hf.tree(mod["gguf_repo"]) or []
    g = hf.parse_files(mod["gguf_repo"], files) or {"quants": {}}
    build = g["quants"].get(quant)
    if not build:
        raise SystemExit("Could not find the %s file in %s." % (quant, mod["gguf_repo"]))
    by_path = {f["path"]: f for f in files if f.get("type") == "file"}
    wanted = [by_path[p] for p in (build.get("files") or [build["file"]])]
    if mod.get("vision"):
        proj = [f for f in files if "mmproj" in f["path"].lower() and f["path"].endswith(".gguf")
                and (f.get("size") or 0) > 10_000_000]
        proj.sort(key=lambda f: (0 if "q8_0" in f["path"].lower() else 1, f.get("size") or 0))
        wanted += proj[:1]
    folder = os.path.join(paths.home(), "downloads")
    os.makedirs(folder, exist_ok=True)
    local = {}
    for f in wanted:
        fname = os.path.basename(f["path"])
        dest = os.path.join(folder, fname)
        url = hf.file_url(mod["gguf_repo"], f["path"])
        ui.info("Downloading %s" % ui.grey(fname))
        local[fname] = (dest, ollama.download(url, dest, f.get("size")))
    ollama.import_gguf(name, local, system_prompt(), ctx)
    for dest, _ in local.values():
        try:
            os.remove(dest)                  # Ollama keeps its own copy in its blob store
        except OSError:
            pass


def cmd_install(args):
    m = machine_from(args)
    cat = catalog.load()
    mod = resolve(cat, args.model, m)
    p = catalog.plan(mod, m, args.quant)
    if not p:
        raise SystemExit("%s is too big for this computer. Run `uncaged pick` for what fits." % mod["name"])
    ctx = args.ctx or p["ctx"]
    ref = catalog.ref(mod, p["quant"])
    if not ui.JSON:
        for line in fmt_model(dict(mod, plan=p)):
            ui.info(line)
        if p["verdict"] == "slow":
            ui.warn("This model only fits partly on the CPU, so it will answer slowly.")
    big = p["size_gb"] > LARGE_GB
    if big and not os.environ.get("UNCAGED_ALLOW_LARGE"):
        if not ui.ask_yes_no("This is a %.1f GB download. Continue?" % p["size_gb"], default=False, force_ask=True):
            raise SystemExit("Stopped before the big download. Set UNCAGED_ALLOW_LARGE=1 to allow it without asking.")
    elif not ui.ask_yes_no("Download %s (%.1f GB) from Hugging Face and set it up?" % (mod["name"], p["size_gb"])):
        return
    ensure_ollama(may_install=True)
    name = args.name or ollama.MODEL
    if catalog.is_direct(mod, p["quant"]):
        n = len(mod["files"][p["quant"]])
        ui.info("This build is %s, so uncaged downloads it itself and hands it to Ollama." % (
            "split into %d files" % n if n > 1 else "not in the usual place for Ollama"))
        ok, error = False, None
    else:
        ui.info("Pulling %s" % ui.grey(ref))
        ok, error = ollama.pull(ref)
    base = ref
    if ok:
        ollama.create(name, ref, system_prompt(), ctx)
    elif error is None:
        install_direct(mod, p["quant"], name, ctx)
        base = None
    elif ollama.network_blocked(error):
        ui.warn("Ollama blocked the download: your network resolves Hugging Face's CDN to a private or fake IP "
                "(VPNs and proxies in TUN / fake-IP mode do this). uncaged will download the file itself.")
        install_direct(mod, p["quant"], name, ctx)
        base = None
    else:
        raise SystemExit("Ollama could not download the model: %s" % error)
    st = paths.load_state()
    st.setdefault("pulled", [])
    if base and base not in st["pulled"]:
        st["pulled"].append(base)
    st.setdefault("created", [])
    if name not in st["created"]:
        st["created"].append(name)
    st.setdefault("models", {})[name] = {"ref": ref, "base": base or name, "ctx": ctx, "id": mod["id"]}
    paths.save_state(st)
    ui.ok("Created %s (%s context)" % (ui.bold(name), ctx_label(ctx)))
    ui.info("Testing the speed ...")
    sp = speed_check(name)
    caps = ollama.capabilities(name)
    result = {"model": mod["id"], "ref": ref, "name": name, "quant": p["quant"], "ctx": ctx,
              "size_gb": p["size_gb"], "capabilities": caps, **sp}
    if mod.get("vision") and caps and "vision" not in caps:
        ui.warn("This model can read images, but Ollama did not load its image projector, so image input is off.")
    if ui.JSON:
        return emit(result)
    feel = "smooth" if sp["tokens_per_s"] >= 10 else "usable" if sp["tokens_per_s"] >= 5 else "slow"
    ui.title("Done. Your uncaged AI is ready.")
    ui.block([("Model", "%s  (%s, %.1f GB)" % (mod["name"], p["quant"], p["size_gb"])),
              ("Speed", "%.1f tokens/s, %s%s" % (sp["tokens_per_s"], feel,
                        "" if sp["gpu_percent"] is None else ", %d%% on the GPU" % sp["gpu_percent"])),
              ("Memory", "%s tokens of context" % format(ctx, ",")),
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
    for name, info in st.get("models", {}).items():
        if ollama.has(name):
            ollama.create(name, info.get("base") or info["ref"], system_prompt(), info["ctx"])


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
        return
    paths.save_state(st)
    ui.ok("System prompt saved.")
    if ollama.running():
        rebuild()


def cmd_update(args):
    m = machine_from(args)
    old = catalog.load()
    before = catalog.picks(old, m).get("best")
    try:
        data = net.get_json(CATALOG_URL, timeout=60)
    except Exception as e:
        raise SystemExit("Could not download the catalog: %s" % e)
    if not data.get("models"):
        raise SystemExit("The downloaded catalog is empty; keeping the current one.")
    with open(paths.user_catalog(), "w", encoding="utf-8") as f:
        json.dump(data, f)
    after = catalog.picks(data, m).get("best")
    ui.ok("Catalog updated: %d models (%s)." % (len(data["models"]), data.get("updated")))
    if before and after and before["model"]["id"] != after["model"]["id"]:
        ui.info("A stronger pick for this computer: %s. Run `uncaged install best`." % ui.bold(after["model"]["name"]))
    emit({"updated": data.get("updated"), "best": after and after["model"]["id"]})


def cmd_remove(args):
    st = paths.load_state()
    if not st.get("created") and not st.get("pulled"):
        ui.info("Nothing to remove: uncaged has not installed any model.")
        return
    if ollama.running() or ollama.start():
        for name in list(st.get("created", [])) + list(st.get("pulled", [])):
            if ollama.has(name) and ui.ask_yes_no("Remove %s from Ollama?" % name):
                ollama.delete(name)
                ui.ok("Removed %s" % name)
    st["created"], st["pulled"], st["models"] = [], [], {}
    paths.save_state(st)
    if st.get("installed_ollama"):
        ui.info("uncaged installed Ollama. Uninstall it from your system settings if you no longer need it.")
    ui.dim("To remove uncaged itself, delete %s and the uncaged launcher." % paths.home())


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
    for i, k in enumerate(keys, 1):
        mod = lanes[k]["model"]
        ui.info("  %s %s  %s" % (ui.accent(str(i)), ui.bold(lanes[k]["title"].ljust(14)),
                                 "%s  %s" % (mod["name"], ui.grey("(%s, %.1f GB, %s ctx)" % (
                                     mod["plan"]["quant"], mod["plan"]["size_gb"], ctx_label(mod["plan"]["ctx"]))))))
    ui.info("  %s %s  %s" % (ui.accent("t"), ui.bold("Top on HF".ljust(14)),
                             ui.grey("the most downloaded uncensored models that fit here")))
    ui.info("  %s %s  %s" % (ui.accent("p"), ui.bold("Paste my own".ljust(14)), ui.grey("any GGUF repo from Hugging Face")))
    a = ui.ask("\nYour choice [1]:", "1").lower()
    if a == "t":
        tops = catalog.top(cat, m, 10, fits_only=True)
        if not tops:
            raise SystemExit("None of the most downloaded models fits this computer.")
        for i, mod in enumerate(tops, 1):
            ui.info("  %s %s  %s" % (ui.accent(str(i).rjust(2)), mod["name"][:48].ljust(48), ui.grey(
                "#%d, %s/mo, %s, %.1f GB" % (mod["hf_rank"], downloads(mod["downloads"]),
                                             mod["plan"]["quant"], mod["plan"]["size_gb"]))))
        b = ui.ask("\nWhich one [1]:", "1")
        args.model = tops[int(b) - 1 if b.isdigit() and 1 <= int(b) <= len(tops) else 0]["id"]
    elif a == "p":
        args.model = ui.ask("Paste a model (org/name-GGUF or an ollama run hf.co/... command):")
    elif a.isdigit() and 1 <= int(a) <= len(keys):
        args.model = keys[int(a) - 1]
    else:
        args.model = keys[0]
    args.quant = args.ctx = args.name = None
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
    args = ap.parse_args(argv)
    ui.JSON = getattr(args, "json", False)
    ui.YES = getattr(args, "yes", False)
    try:
        args.fn(args)
    except KeyboardInterrupt:
        ui.info("")
        return 130
    return 0
