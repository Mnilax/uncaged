"""Where uncaged keeps its files."""
import json
import os
import tempfile
from contextlib import contextmanager

PKG = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PKG)


def home():
    h = os.environ.get("UNCAGED_HOME") or os.path.join(os.path.expanduser("~"), ".uncaged")
    os.makedirs(h, exist_ok=True)
    return h


def bundled_catalog():
    return os.path.join(ROOT, "data", "catalog.json")


def user_catalog():
    return os.path.join(home(), "catalog.json")


def state_file():
    return os.path.join(home(), "state.json")


def load_state():
    try:
        with open(state_file(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def atomic_json(dest, value):
    f = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(dest), delete=False)
    try:
        with f:
            json.dump(value, f, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, dest)
    finally:
        if os.path.exists(f.name):
            os.unlink(f.name)


def save_state(state):
    atomic_json(state_file(), state)


@contextmanager
def editing():
    """Serialize install/remove/rebuild across CLI processes. The OS releases locks on exit."""
    with open(os.path.join(home(), "state.lock"), "a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Another uncaged operation is in progress. Try again when it finishes.") from exc
        yield
