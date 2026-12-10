#!/usr/bin/env bash
# uncaged installer for macOS and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/Mnilax/uncaged/main/install.sh | bash
#
# What it does (safe to run again):
#   1. Finds Python 3.9+. If there is none, installs uv from astral.sh and gets Python 3.12 with it.
#   2. Puts uncaged in ~/.uncaged/app (git clone/pull, or the main branch zip without git).
#   3. Adds the `uncaged` command to ~/.local/bin.
#   4. Starts uncaged.
# It never uses sudo. Set UNCAGED_NO_RUN=1 to skip step 4.
set -euo pipefail

REPO="${UNCAGED_REPO:-Mnilax/uncaged}"
HOME_DIR="${UNCAGED_HOME:-$HOME/.uncaged}"
APP="$HOME_DIR/app"
BIN="$HOME/.local/bin"

say() { printf '\033[38;5;208m›\033[0m %s\n' "$*"; }
die() { printf '\033[31m✗\033[0m %s\n' "$*" >&2; exit 1; }

find_python() {
  for p in python3 python3.13 python3.12 python3.11 python3.10 python3.9 python; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
      command -v "$p"; return 0
    fi
  done
  return 1
}

PY="$(find_python || true)"
if [ -z "$PY" ]; then
  say "Python 3.9+ not found. Installing uv (astral.sh) to get Python 3.12, no sudo needed."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  uv python install 3.12
  PY="$(uv python find 3.12)"
fi
say "Python: $PY"

mkdir -p "$HOME_DIR" "$BIN"
if command -v git >/dev/null 2>&1; then
  if [ -d "$APP/.git" ]; then
    say "Updating uncaged"
    git -C "$APP" pull --ff-only --quiet
  else
    rm -rf "$APP"
    say "Downloading uncaged"
    git clone --depth 1 --quiet "https://github.com/$REPO.git" "$APP"
  fi
else
  say "Downloading uncaged (zip)"
  tmp="$(mktemp -d)"
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.zip" -o "$tmp/u.zip"
  "$PY" -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$tmp/u.zip" "$tmp"
  rm -rf "$APP"
  mv "$tmp"/*-main "$APP"
  rm -rf "$tmp"
fi

cat > "$BIN/uncaged" <<EOF
#!/usr/bin/env bash
exec "$PY" "$APP/uncaged.py" "\$@"
EOF
chmod +x "$BIN/uncaged"
say "Installed the uncaged command in $BIN"

case ":$PATH:" in
  *":$BIN:"*) ;;
  *)
    for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
      if [ -f "$rc" ] && ! grep -q 'uncaged installer' "$rc"; then
        printf '\nexport PATH="$HOME/.local/bin:$PATH"  # added by the uncaged installer\n' >> "$rc"
      fi
    done
    export PATH="$BIN:$PATH"
    say "Added ~/.local/bin to your PATH (open a new terminal to use \`uncaged\` there)."
    ;;
esac

if [ -z "${UNCAGED_NO_RUN:-}" ]; then
  # Reattach stdin to the terminal: under `curl | bash` it is the script itself.
  if [ -r /dev/tty ]; then exec "$BIN/uncaged" < /dev/tty; else exec "$BIN/uncaged"; fi
fi
