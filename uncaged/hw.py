"""Detect the machine: OS, CPU, RAM, GPUs, free disk, and the memory budget for a model."""
import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys

GB = 1024 ** 3

# Simulated machines for tests and for the README table.
PROFILES = {
    "laptop-8gb":  {"os": "Windows 11", "cpu": "Laptop CPU", "cores": 8, "ram_gb": 8, "gpus": [], "free_disk_gb": 200},
    "laptop-16gb": {"os": "Windows 11", "cpu": "Laptop CPU", "cores": 8, "ram_gb": 16, "gpus": [], "free_disk_gb": 200},
    "rtx3060":     {"os": "Windows 11", "cpu": "Desktop CPU", "cores": 12, "ram_gb": 32,
                    "gpus": [{"name": "NVIDIA GeForce RTX 3060", "vendor": "nvidia", "vram_gb": 12, "used_gb": 1.2}], "free_disk_gb": 500},
    "rtx4070":     {"os": "Windows 11", "cpu": "Desktop CPU", "cores": 16, "ram_gb": 32,
                    "gpus": [{"name": "NVIDIA GeForce RTX 4070", "vendor": "nvidia", "vram_gb": 12, "used_gb": 1.2}], "free_disk_gb": 500},
    "rtx5070ti":   {"os": "Windows 11", "cpu": "Desktop CPU", "cores": 16, "ram_gb": 64,
                    "gpus": [{"name": "NVIDIA GeForce RTX 5070 Ti", "vendor": "nvidia", "vram_gb": 16, "used_gb": 1.5}], "free_disk_gb": 800},
    "rtx4090":     {"os": "Linux", "cpu": "Desktop CPU", "cores": 24, "ram_gb": 64,
                    "gpus": [{"name": "NVIDIA GeForce RTX 4090", "vendor": "nvidia", "vram_gb": 24, "used_gb": 0.6}], "free_disk_gb": 1000},
    "rtx5090":     {"os": "Linux", "cpu": "Desktop CPU", "cores": 24, "ram_gb": 96,
                    "gpus": [{"name": "NVIDIA GeForce RTX 5090", "vendor": "nvidia", "vram_gb": 32, "used_gb": 0.6}], "free_disk_gb": 1000},
    "mac-16gb":    {"os": "macOS 15", "cpu": "Apple M3", "cores": 8, "ram_gb": 16, "apple": True, "gpus": [], "free_disk_gb": 300},
    "mac-36gb":    {"os": "macOS 15", "cpu": "Apple M3 Pro", "cores": 12, "ram_gb": 36, "apple": True, "gpus": [], "free_disk_gb": 500},
    "mac-64gb":    {"os": "macOS 15", "cpu": "Apple M4 Max", "cores": 16, "ram_gb": 64, "apple": True, "gpus": [], "free_disk_gb": 1000},
    "mac-128gb":   {"os": "macOS 15", "cpu": "Apple M4 Max", "cores": 16, "ram_gb": 128, "apple": True, "gpus": [], "free_disk_gb": 2000},
}


def _run(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                           timeout=timeout, text=True, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _ram_gb():
    if sys.platform == "win32":
        class MS(ctypes.Structure):
            _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                        ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
        m = MS()
        m.len = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.total / GB
        return 0
    if sys.platform == "darwin":
        out = _run(["sysctl", "-n", "hw.memsize"])
        return int(out.strip()) / GB if out.strip().isdigit() else 0
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024 / GB
    except OSError:
        pass
    return 0


def _cpu():
    name = ""
    if sys.platform == "darwin":
        name = _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
    elif sys.platform.startswith("linux"):
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.startswith("model name"):
                        name = line.split(":", 1)[1].strip()
                        break
        except OSError:
            pass
    elif sys.platform == "win32":
        out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                    "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"], timeout=15)
        name = out.strip()
    return name or platform.processor() or platform.machine()


def _os_name():
    if sys.platform == "darwin":
        return "macOS " + (platform.mac_ver()[0] or "")
    if sys.platform == "win32":
        build = sys.getwindowsversion().build
        return "Windows 11" if build >= 22000 else "Windows 10"
    try:
        with open("/etc/os-release") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.system()


def _nvidia():
    exe = shutil.which("nvidia-smi")
    if not exe and sys.platform == "win32":
        cand = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe")
        exe = cand if os.path.exists(cand) else None
    if not exe:
        return []
    out = _run([exe, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 3:
            try:
                gpus.append({"name": parts[0], "vendor": "nvidia",
                             "vram_gb": round(float(parts[1]) / 1024, 1), "used_gb": round(float(parts[2]) / 1024, 1)})
            except ValueError:
                pass
    return gpus


def _discount_ollama(gpus):
    """VRAM held by models Ollama has loaded is ours to free, not the desktop's: don't count it as in use."""
    if not gpus:
        return
    try:
        from . import ollama
        if not ollama.reachable():
            return
        held = sum(m.get("size_vram", 0) for m in ollama.loaded()) / GB
    except Exception:
        return
    for g in gpus:
        take = min(held, g.get("used_gb", 0))
        g["used_gb"] = round(g["used_gb"] - take, 1)
        held -= take


def _amd_linux():
    gpus = []
    base = "/sys/class/drm"
    if not os.path.isdir(base):
        return gpus
    for card in sorted(os.listdir(base)):
        dev = os.path.join(base, card, "device")
        total = os.path.join(dev, "mem_info_vram_total")
        if re.fullmatch(r"card\d+", card) and os.path.exists(total):
            try:
                t = int(open(total).read()) / GB
                u = int(open(os.path.join(dev, "mem_info_vram_used")).read()) / GB
            except (OSError, ValueError):
                continue
            if t >= 2:
                gpus.append({"name": "AMD Radeon (%s)" % card, "vendor": "amd", "vram_gb": round(t, 1), "used_gb": round(u, 1)})
    return gpus


_WIN_PS = ("$ErrorActionPreference='SilentlyContinue';"
           "Get-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Class\\"
           "{4d36e968-e325-11ce-bfc1-08002be10318}\\0*' | ForEach-Object {"
           "[PSCustomObject]@{name=$_.DriverDesc;qw=$_.'HardwareInformation.qwMemorySize'}} | ConvertTo-Json -Compress")


def _win_other():
    """AMD and Intel Arc cards on Windows, from the display driver registry keys."""
    out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _WIN_PS], timeout=15)
    try:
        data = json.loads(out) if out.strip() else []
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    gpus = []
    for d in data:
        name, qw = d.get("name") or "", d.get("qw")
        if not isinstance(qw, int) or "nvidia" in name.lower():
            continue
        vendor = "amd" if re.search(r"amd|radeon", name, re.I) else "intel" if "arc" in name.lower() else None
        if vendor and qw / GB >= 4:
            gpus.append({"name": name, "vendor": vendor, "vram_gb": round(qw / GB, 1), "used_gb": 1.0})
    return gpus


def detect(profile=None):
    if profile:
        if profile not in PROFILES:
            raise SystemExit("unknown profile %r; choose from %s" % (profile, ", ".join(PROFILES)))
        m = dict(PROFILES[profile])
        m["simulated"] = profile
        return with_budget(m)
    gpus = _nvidia()
    _discount_ollama(gpus)
    if sys.platform == "win32":
        gpus += _win_other()
    elif sys.platform.startswith("linux"):
        gpus += _amd_linux()
    apple = sys.platform == "darwin" and platform.machine() == "arm64"
    home = os.path.expanduser("~")
    m = {
        "os": _os_name(),
        "cpu": _cpu(),
        "cores": os.cpu_count() or 0,
        "ram_gb": round(_ram_gb(), 1),
        "apple": apple,
        "gpus": gpus,
        "free_disk_gb": round(shutil.disk_usage(home).free / GB, 1),
    }
    return with_budget(m)


def with_budget(m):
    """Memory a model may use.

    GPU: VRAM minus what the desktop already holds (at least 1 GB on Windows, 0.5 GB elsewhere).
    Apple Silicon: 75% of unified memory. CPU only: 60% of RAM.
    `offload_gb` adds half of RAM on top of VRAM: a model that only fits there runs, but slowly.
    """
    ram = m.get("ram_gb", 0)
    gpus = [g for g in m.get("gpus", []) if g.get("vendor") in ("nvidia", "amd")]
    reserve = 1.0 if m.get("os", "").startswith("Windows") else 0.5
    if m.get("apple"):
        mode, budget, offload = "apple", ram * 0.75, ram * 0.75
    elif gpus:
        mode = "gpu"
        budget = sum(max(0.0, g["vram_gb"] - max(g.get("used_gb", 0), reserve)) for g in gpus)
        offload = budget + ram * 0.5
    else:
        mode, budget, offload = "cpu", ram * 0.6, ram * 0.6
    m["mode"] = mode
    m["budget_gb"] = round(budget, 1)
    m["offload_gb"] = round(offload, 1)
    return m


def summary(m):
    lines = [("System", m["os"] + ("  (simulated: %s)" % m["simulated"] if m.get("simulated") else "")),
             ("CPU", "%s, %d threads" % (m["cpu"], m["cores"])),
             ("Memory", "%.0f GB%s" % (m["ram_gb"], " unified" if m.get("apple") else ""))]
    if m.get("gpus"):
        for g in m["gpus"]:
            lines.append(("GPU", "%s, %.0f GB VRAM (%.1f GB in use)" % (g["name"], g["vram_gb"], g.get("used_gb", 0))))
    elif m.get("apple"):
        lines.append(("GPU", "Apple Silicon, shares the unified memory"))
    else:
        lines.append(("GPU", "none found, runs on the CPU"))
    lines.append(("Free disk", "%.0f GB" % m["free_disk_gb"]))
    lines.append(("AI budget", "%.1f GB for the model" % m["budget_gb"]))
    busy = sum(g.get("used_gb", 0) for g in m.get("gpus", []))
    if busy >= 3 and not m.get("simulated"):
        lines.append(("Tip", "%.1f GB of VRAM is in use by other apps. Close games, editors or browsers for a bigger budget." % busy))
    return lines
