"""Terminal output: colors, prompts, a progress bar. Quiet in --json mode."""
import os
import sys
import time

JSON = False          # set by the CLI: no colors, no questions, nothing but JSON on stdout
YES = False           # --yes: answer yes to every question (big downloads still ask)

_COLOR = (sys.stdout.isatty() or bool(os.environ.get("FORCE_COLOR"))) and not os.environ.get("NO_COLOR")
if _COLOR and sys.platform == "win32":
    os.system("")     # enables ANSI escapes in the Windows console


def _c(code, s):
    return "\x1b[%sm%s\x1b[0m" % (code, s) if _COLOR and not JSON else s


def bold(s):
    return _c("1", s)


def accent(s):
    return _c("38;5;208", s)


def green(s):
    return _c("32", s)


def red(s):
    return _c("31", s)


def grey(s):
    return _c("90", s)


def _out(s=""):
    if not JSON:
        print(s, flush=True)


def _err_out(s):
    print(s, file=sys.stderr, flush=True)


def info(s=""):
    _out(s)


def dim(s):
    _out(grey(s))


def ok(s):
    _out(green("✓ ") + s)


def warn(s):
    _err_out(_c("33", "! ") + s) if not JSON else _err_out("warning: " + s)


def err(s):
    _err_out(red("✗ ") + s)


def title(s):
    _out("")
    _out(bold(accent(s)))


def block(rows):
    w = max(len(k) for k, _ in rows)
    for k, v in rows:
        _out("  %s  %s" % (grey(k.ljust(w)), v))


def ask_yes_no(q, default=True, force_ask=False):
    if YES and not force_ask:
        return True
    if JSON or not sys.stdin.isatty():
        # Nobody to ask: never take a "yes" for granted. Pass --yes to agree up front.
        warn("%s  (no terminal to ask; answering no, pass --yes to agree)" % q)
        return False
    hint = "[Y/n]" if default else "[y/N]"
    try:
        a = input("%s %s " % (bold(q), grey(hint))).strip().lower()
    except EOFError:
        return default
    return default if not a else a.startswith("y")


def ask(q, default=""):
    if JSON or not sys.stdin.isatty():
        return default
    try:
        a = input("%s " % bold(q)).strip()
    except EOFError:
        return default
    return a or default


def table(headers, rows):
    if JSON:
        return
    cols = list(zip(*([headers] + rows))) if rows else [[h] for h in headers]
    widths = [max(len(_plain(str(x))) for x in c) for c in cols]
    line = "  ".join(bold(h.ljust(w)) for h, w in zip(headers, widths))
    _out("  " + line)
    for r in rows:
        _out("  " + "  ".join(_pad(str(x), w) for x, w in zip(r, widths)))


def _plain(s):
    import re
    return re.sub(r"\x1b\[[0-9;]*m", "", s)


def _pad(s, w):
    return s + " " * (w - len(_plain(s)))


class Progress:
    def __init__(self):
        self.active, self.t0, self.b0 = False, time.time(), 0

    def update(self, done, total, label=""):
        if JSON:
            return
        if not self.active:
            self.active, self.t0, self.b0 = True, time.time(), done
        frac = done / total if total else 0
        width = 28
        fill = int(frac * width)
        speed = (done - self.b0) / max(0.1, time.time() - self.t0) / 1e6
        s = "\r  %s %s %5.1f%%  %.1f / %.1f GB  %5.1f MB/s " % (
            label, accent("█" * fill) + grey("░" * (width - fill)), frac * 100, done / 1e9, total / 1e9, speed)
        sys.stdout.write(s)
        sys.stdout.flush()

    def done(self):
        if self.active and not JSON:
            sys.stdout.write("\n")
            sys.stdout.flush()
        self.active = False
