"""Small JSON files for Studio: read one, or change one under a lock.

Links between tasks and playbooks, dismissed items and proposals each live in
their own file below ``STATE_DIR/studio``. A change is read, applied and written
back while a file lock is held, so two requests, or a request and a background
thread, never lose each other's work. The write goes through a temporary file:
a reader sees the old or the new version, never half of one.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.RLock()


def folder(*parts: str) -> Path:
    from api import studio

    path = studio._dir().joinpath(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


def person_key(email: str) -> str:
    """File name for one person's private data; the address itself is not in it."""
    email = str(email or "").strip().lower()
    if not email:
        raise PermissionError("Sign in first")
    return hashlib.sha256(("studio-tasks|" + email).encode()).hexdigest()[:32]


def read(path: Path, default: Any) -> Any:
    """The stored data, or ``default`` when the file is missing or unreadable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


@contextlib.contextmanager
def _locked(path: Path):
    with _LOCK:
        with open(path.with_suffix(".lock"), "a+", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def change(path: Path, default: Any, apply: Callable[[Any], Any]) -> Any:
    """Apply ``apply(data)`` to the stored data and save it; returns its result.

    ``apply`` changes the data in place. When it raises, nothing is saved. An
    existing file that cannot be read stops the change: overwriting it would
    throw away what it holds.
    """
    with _locked(path):
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, type(default)):
                raise RuntimeError("Studio data has an unexpected shape")
        else:
            data = json.loads(json.dumps(default))
        result = apply(data)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        return result
