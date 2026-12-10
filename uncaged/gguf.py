"""Read the metadata header of a remote GGUF file with HTTP range requests.

Only the first few megabytes are fetched: enough to learn the architecture
(layers, KV heads, head width, sliding window) and size the KV cache exactly,
without downloading the model.
"""
import math
import struct

from . import net

# GGUF value types
_U8, _I8, _U16, _I16, _U32, _I32, _F32, _BOOL, _STR, _ARR, _U64, _I64, _F64 = range(13)
_FIXED = {_U8: "<B", _I8: "<b", _U16: "<H", _I16: "<h", _U32: "<I", _I32: "<i",
          _F32: "<f", _BOOL: "<?", _U64: "<Q", _I64: "<q", _F64: "<d"}

CHUNK = 1 << 20          # fetch 1 MiB at a time
MAX_BYTES = 48 << 20     # give up past 48 MiB of header


class _Remote:
    def __init__(self, url):
        self.url, self.buf, self.pos = url, b"", 0

    def _need(self, n):
        while len(self.buf) < self.pos + n:
            if len(self.buf) >= MAX_BYTES:
                raise ValueError("GGUF header too large")
            start = len(self.buf)
            want = max(CHUNK, self.pos + n - start)
            data = net.get_range(self.url, start, start + want - 1)
            if not data:
                raise ValueError("GGUF file ended early")
            self.buf += data

    def read(self, n):
        self._need(n)
        out = self.buf[self.pos:self.pos + n]
        self.pos += n
        return out

    def unpack(self, fmt):
        return struct.unpack(fmt, self.read(struct.calcsize(fmt)))[0]

    def string(self):
        return self.read(self.unpack("<Q")).decode("utf-8", "replace")

    def value(self, vtype, keep=True):
        if vtype in _FIXED:
            return self.unpack(_FIXED[vtype])
        if vtype == _STR:
            return self.string()
        if vtype == _ARR:
            itype, count = self.unpack("<I"), self.unpack("<Q")
            if itype in _FIXED and not keep:
                self.read(struct.calcsize(_FIXED[itype]) * count)   # skip in one step
                return None
            items = [self.value(itype, keep) for _ in range(count)]
            return items if keep else None
        raise ValueError("unknown GGUF type %d" % vtype)


def _wanted(key):
    return not key.startswith("tokenizer.")


def read_header(url):
    """Return the metadata dict of a GGUF file (tokenizer arrays skipped)."""
    r = _Remote(url)
    if r.read(4) != b"GGUF":
        raise ValueError("not a GGUF file")
    version = r.unpack("<I")
    if version < 2:
        raise ValueError("GGUF v1 is not supported")
    r.unpack("<Q")                       # tensor count
    kv_count = r.unpack("<Q")
    meta = {}
    for _ in range(kv_count):
        key = r.string()
        vtype = r.unpack("<I")
        keep = _wanted(key)
        val = r.value(vtype, keep)
        if keep:
            meta[key] = val
    return meta


def arch_info(meta):
    """Pick the numbers that decide the KV cache size out of a header."""
    arch = meta.get("general.architecture", "")

    def g(name, default=None):
        return meta.get("%s.%s" % (arch, name), default)

    layers = int(g("block_count", 0) or 0)
    heads = g("attention.head_count", 0) or 0
    kv = g("attention.head_count_kv", heads)
    embd = int(g("embedding_length", 0) or 0)
    head_max = heads if isinstance(heads, int) else max(heads or [1])
    key_len = g("attention.key_length") or (embd // head_max if head_max else 0)
    val_len = g("attention.value_length") or key_len
    if isinstance(kv, list):
        kv_per_layer = [int(x) for x in kv]
    else:
        kv_per_layer = [int(kv or 0)] * layers
    info = {
        "arch": arch,
        "layers": layers,
        "kv_per_layer": kv_per_layer,
        "key_len": int(key_len or 0),
        "val_len": int(val_len or 0),
        "sliding_window": int(g("attention.sliding_window", 0) or 0),
        "full_attention_interval": int(g("full_attention_interval", 0) or 0),
        "context_length": int(g("context_length", 0) or 0),
        "experts": int(g("expert_count", 0) or 0),
        "vision": any(k.startswith("clip.") for k in meta),
    }
    return compact(info)


def compact(info):
    """Store kv heads as one number when every layer has the same count."""
    kvs = info.get("kv_per_layer") or []
    if kvs and all(x == kvs[0] for x in kvs):
        info["kv_heads"] = kvs[0]
        info.pop("kv_per_layer")
    return info


def kv_bytes(info, ctx, bytes_per_el=2):
    """KV cache bytes for `ctx` tokens (f16 cache, Ollama's default).

    Hybrid models (linear attention every few layers) only cache the full
    attention layers. Sliding-window models cap the local layers at the window.
    The estimate errs on the high side, so a model that "fits" really fits.
    """
    layers = info.get("layers") or 0
    if not layers:
        return None
    kvs = info.get("kv_per_layer") or [info.get("kv_heads", 0)] * layers
    per_tok_layer = [k * (info.get("key_len", 0) + info.get("val_len", 0)) * bytes_per_el for k in kvs]
    # A per-layer head list already marks linear layers with 0 heads.
    interval = 0 if info.get("kv_per_layer") else (info.get("full_attention_interval") or 0)
    window = info.get("sliding_window") or 0
    total = 0.0
    for i, b in enumerate(per_tok_layer):
        if not b:
            continue
        if interval > 1 and (i + 1) % interval:
            continue                       # linear-attention layer: tiny fixed state, ignore
        if window and window < ctx and _is_local(info, i):
            total += b * window
        else:
            total += b * ctx
    return int(total)


def _is_local(info, i):
    # Gemma-style: 5 local layers then 1 global. Others with a window: treat
    # every layer as local except one in six, which overestimates a little.
    return (i + 1) % 6 != 0


def human_gb(n):
    return math.ceil(n / 1e8) / 10 if n else 0
