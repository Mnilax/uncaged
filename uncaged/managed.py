"""Keep track of tags we created. Never infer ownership from a name or model family."""
import os
import re
import shutil

from . import catalog, hf, net, ollama, paths, ui


def owned(state, name, row):
    stamp = state.get("owned", {}).get(ollama.key(name))
    return bool(row and stamp and stamp.get("server") == ollama.HOST
                and stamp.get("digest") and stamp["digest"] == row.get("digest"))


def target(state, name, rows):
    if not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)?(?::[\w.-]+)?", name) or ollama.remote({"name": name}):
        raise ValueError("Use a local Ollama model name, e.g. --name uncaged-work.")
    if any(ollama.key(r) == ollama.key(name) for r in state.get("pulled", [])):
        raise ValueError("That name is used for a base model. Choose another --name.")
    row = rows.get(ollama.key(name))
    if row and not owned(state, name, row):
        raise ValueError("Tag %s already exists or changed. Keeping it. Choose a different --name." % name)
    return row


def record(state, group, name, details=None):
    row = ollama.inventory().get(ollama.key(name))
    if not row or not row.get("digest") or ollama.remote(row):
        raise RuntimeError("Could not verify the new tag %s. It won't be removed automatically." % name)
    names = state.setdefault(group, [])
    for old in list(names):
        if ollama.key(old) == ollama.key(name):
            names.remove(old)
            if details:
                state.get("models", {}).pop(old, None)
    names.append(name)
    state.setdefault("owned", {})[ollama.key(name)] = {"digest": row["digest"], "server": ollama.HOST}
    if details is not None:
        state.setdefault("models", {})[name] = details
    paths.save_state(state)


def forget(state, name):
    for group in ("created", "pulled"):
        state[group] = [n for n in state.get(group, []) if ollama.key(n) != ollama.key(name)]
    state.get("owned", {}).pop(ollama.key(name), None)
    state.get("models", {}).pop(name, None)
    paths.save_state(state)


def remove(state):
    result = {"removed": [], "absent": [], "kept": {}, "errors": {}}
    for name in list(state.get("created", [])) + list(state.get("pulled", [])):
        try:
            stamp = state.get("owned", {}).get(ollama.key(name))
            if not stamp or stamp.get("server") != ollama.HOST:
                result["kept"][name] = "ownership not verified"
                continue
            row = ollama.inventory().get(ollama.key(name))
            if not row:
                forget(state, name)
                result["absent"].append(name)
                continue
            if not owned(state, name, row):
                result["kept"][name] = "tag changed"
                continue
            if any(ollama.key(info["base"]) == ollama.key(name) and ollama.key(alias) != ollama.key(name)
                   for alias, info in state.get("models", {}).items() if info.get("base")):
                result["kept"][name] = "still used by a retained model"
                continue
            if not ui.ask_yes_no("Remove %s from Ollama?" % name, default=False):
                result["kept"][name] = "declined"
                continue
            fresh = ollama.inventory().get(ollama.key(name))
            if not owned(state, name, fresh):
                result["kept"][name] = "tag changed during confirmation"
                continue
            ollama.delete(fresh["name"])
            if ollama.has(name):
                raise RuntimeError("Ollama still lists this tag")
            forget(state, name)
            result["removed"].append(name)
            ui.ok("Removed %s" % name)
        except (ValueError, OSError, RuntimeError) as exc:
            result["errors"][name] = str(exc)
    for name, reason in result["kept"].items():
        ui.info("Kept %s (%s)" % (name, reason))
    for name, reason in result["errors"].items():
        ui.err("Could not remove %s: %s" % (name, reason))
    return result


def direct_files(mod, quant):
    """Pin both the paths and the expected SHA-256s to one HF revision, including the projector."""
    repo = mod["gguf_repo"]
    data = net.get_json(f"{hf.HF}/api/models/{repo}?blobs=true", timeout=60)
    revision = data.get("sha") or ""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Hugging Face did not supply a revision. Retry later.")
    files = [dict(f, type="file", path=f["rfilename"]) for f in data.get("siblings", [])]
    build = (hf.parse_files(repo, files) or {}).get("quants", {}).get(quant)
    if not build or build["bytes"] != mod["quants"][quant]:
        raise ValueError("This build changed on Hugging Face. Update the catalog, then review the new fit.")
    lookup = {f["path"]: f for f in files}
    wanted = [lookup[p] for p in (build.get("files") or [build["file"]])]
    if mod.get("vision"):
        projectors = [f for f in files if "mmproj" in f["path"].lower() and f["path"].endswith(".gguf")
                      and (f.get("size") or 0) > 10_000_000]
        projectors.sort(key=lambda f: ("q8_0" not in f["path"].lower(), f["size"]))
        wanted += projectors[:1]
    names = set()
    for f in wanted:
        basename = os.path.basename(f["path"]).lower()
        if basename in names or not re.fullmatch(r"[0-9a-fA-F]{64}", (f.get("lfs") or {}).get("sha256", "")):
            raise ValueError("Incomplete checksum metadata or duplicate file name in this build.")
        names.add(basename)
        f["url"] = hf.file_url(repo, f["path"], revision)
    return wanted


def check_space(files, machine):
    if not files:
        return
    total = sum(f["size"] for f in files)
    # Check actual free space again after any partial pull. Ollama may keep its blobs on a different volume.
    free = min(machine["free_disk_gb"] * catalog.GB, shutil.disk_usage(paths.home()).free)
    model_dir = os.environ.get("OLLAMA_MODELS")
    if model_dir and os.path.isdir(model_dir):
        free = min(free, shutil.disk_usage(model_dir).free)
    if total * 2 + 5 * catalog.GB > free:
        raise ValueError("Direct import needs %.1f GB free for both copies and working space." %
                         (total * 2 / catalog.GB + 5))


def import_files(files, name, state, system, ctx):
    local = {}
    for f in files:
        sha = f["lfs"]["sha256"].lower()
        dest = os.path.join(paths.home(), "downloads", sha + ".part")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        label = os.path.basename(f["path"])
        ui.info("Downloading %s" % ui.grey(label))
        local[label] = (dest, ollama.download(f["url"], dest, f["size"], sha))
    target(state, name, ollama.inventory())
    ollama.import_gguf(name, local, system, ctx)
    for dest, _ in local.values():
        try:
            os.remove(dest)
        except OSError:
            pass
