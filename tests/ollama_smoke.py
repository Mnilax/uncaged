"""Optional offline test. Requires an installed Ollama executable. No user models or downloads."""
import hashlib
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from uncaged import managed, ollama, paths, ui


def fixture():
    """A synthetic GGUF sufficient for import, metadata and deletion. Never run inference on it."""
    def string(text):
        data = text.encode("ascii")
        return struct.pack("<Q", len(data)) + data

    fields = {"general.architecture": "llama", "general.name": "test fixture", "general.file_type": 0,
              "llama.context_length": 64, "llama.embedding_length": 32, "llama.block_count": 1,
              "llama.attention.head_count": 1, "llama.attention.head_count_kv": 1}
    data = struct.pack("<4sIQQ", b"GGUF", 3, 1, len(fields))
    for k, v in fields.items():
        data += string(k)
        data += struct.pack("<I", 8) + string(v) if isinstance(v, str) else struct.pack("<II", 4, v)
    data += string("token_embd.weight") + struct.pack("<IQQIQ", 2, 32, 32, 0, 0)
    return data + bytes(-len(data) % 32 + 32 * 32 * 4)


def check(exe, root):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        addr = "127.0.0.1:%s" % sock.getsockname()[1]
    ollama.HOST = "http://" + addr
    os.environ["UNCAGED_HOME"] = str(root / "state")
    env = {k: v for k, v in os.environ.items() if not k.startswith("OLLAMA_")}
    env.update(HOME=str(root), USERPROFILE=str(root), OLLAMA_HOST=addr,
               OLLAMA_MODELS=str(root / "models"), OLLAMA_NO_CLOUD="1")
    proc = subprocess.Popen([exe, "serve"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        until = time.monotonic() + 30
        while not ollama.reachable():
            if proc.poll() is not None or time.monotonic() > until:
                raise RuntimeError("Could not start isolated Ollama")
            time.sleep(.15)
        if proc.poll() is not None or ollama.inventory():
            raise RuntimeError("Expected a new server and an empty model inventory")
        print("Ollama", ollama.version())
        data = fixture()
        f = root / "fixture.gguf"
        f.write_bytes(data)
        name = "uncaged-test-" + uuid.uuid4().hex
        sha = hashlib.sha256(data).hexdigest()
        ollama.import_gguf(name, {f.name: (str(f), sha)}, "test", 64)
        if not (root / "models" / "blobs" / ("sha256-" + sha)).is_file():
            raise RuntimeError("Fixture not present in the isolated model directory")
        assert ollama.inspect_model(name)["digest"]
        state = {}
        managed.record(state, "created", name)
        ui.YES = True
        assert managed.remove(paths.load_state())["removed"] == [name]
        assert not ollama.inventory()
        print("PASS: isolated import, show, ownership and DELETE")
    except urllib.error.HTTPError as err:
        print(err.read(500).decode(errors="replace"))
        raise
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == "__main__":
    binary = ollama.binary()
    if not binary:
        raise SystemExit("Install Ollama separately to run this optional test.")
    with tempfile.TemporaryDirectory() as folder:
        check(binary, Path(folder))
