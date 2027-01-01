"""Offline multilingual ranking. Only vectors keyed by digests are cached in RAM."""

import hashlib
import logging
import os
import threading
import platform
import sys
from collections import OrderedDict
from pathlib import Path

_lock = threading.Lock()
_cache = OrderedDict()
_model = None
log = logging.getLogger(__name__)


def encode(texts):
    global _model
    path = os.getenv("SP_WEBUI_MEMORY_MODEL")
    if not path:
        return None
    with _lock:
        # The signed cloud layer carries both pinned native wheel sets.
        # Load only the matching ABI from the immutable image.
        runtime = Path("/opt/synthpulse/memory-runtime") / platform.machine()
        if runtime.is_dir() and str(runtime) not in sys.path:
            sys.path.append(str(runtime))
        import numpy as np
        if _model is None:
            import onnxruntime as rt
            from tokenizers import Tokenizer

            opts = rt.SessionOptions()
            opts.intra_op_num_threads = 2
            opts.inter_op_num_threads = 1
            opts.enable_cpu_mem_arena = False
            tokenizer = Tokenizer.from_file(str(Path(path) / "tokenizer.json"))
            tokenizer.enable_truncation(max_length=128)
            tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
            _model = (
                tokenizer,
                rt.InferenceSession(
                    str(Path(path) / "model.onnx"),
                    opts,
                    providers=["CPUExecutionProvider"],
                ),
            )
        tokenizer, model = _model
        keys = [hashlib.sha256(t.encode()).digest() for t in texts]
        missing = {k: t for k, t in zip(keys, texts) if k not in _cache}
        found = {k: _cache[k] for k in keys if k in _cache}
        for start in range(0, len(missing), 8):
            batch = list(missing)[start : start + 8]
            tokens = tokenizer.encode_batch([missing[k] for k in batch])
            mask = np.asarray([t.attention_mask for t in tokens], dtype=np.int64)
            data = {
                "input_ids": np.asarray([t.ids for t in tokens], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            hidden = model.run(None, data)[0]
            pooled = (hidden * mask[:, :, None]).sum(axis=1)
            vectors = pooled / np.maximum(
                np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9
            )
            for k, v in zip(batch, vectors):
                found[k] = _cache[k] = v.astype(np.float32)
                if len(_cache) > 2048:
                    _cache.popitem(last=False)
        return np.stack([found[k] for k in keys])


def rank(query, items):
    if not items:
        return {}
    try:
        # Keep each call bounded even with a large organization bank.
        pairs = list(items.items())[:128]
        vectors = encode([query[:1024]] + [text for _, text in pairs])
        if vectors is not None:
            return {
                key: float(score)
                for (key, _), score in zip(pairs, vectors[1:] @ vectors[0])
                if score >= 0.58
            }
    except Exception as exc:
        log.warning("Vector ranking unavailable (%s)", type(exc).__name__)
    return {}
