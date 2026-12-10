"""Where uncaged keeps its files."""
import json
import os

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


def save_state(state):
    tmp = state_file() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, state_file())
