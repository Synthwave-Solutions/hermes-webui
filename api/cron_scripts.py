"""Scheduled-task scripts: read, edit and AI-revise them from the Tasks tab.

A script job (``no_agent``) or an agent job with a pre-run ``script`` runs a
file from its store's ``<HERMES_HOME>/scripts`` directory. Those scripts often
call further scripts (``$HOME/.hermes/scripts/x.py``, ``python3 y.py``,
``source lib.sh``, ``from helper import z``). This module resolves that whole
tree so an admin can read every file, edit it in the browser and ask the model
for a revision, without SSH.

Access is cron-admin only: these files run on the host outside governance, so
writing one is code execution. Sensitive files (``.env``, keys, tokens,
cookies, credentials) are never served or written, even when a script names
them. Every save keeps a backup and runs a syntax check first.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

HOME = Path(os.path.expanduser("~")).resolve()
BACKUP_ROOT = HOME / ".hermes" / "backups" / "cron-scripts"
MAX_DEPTH = 4
MAX_FILES = 60
MAX_FILE_BYTES = 512 * 1024
INLINE_BUDGET = 900 * 1024
AI_CONTEXT_BUDGET = 60 * 1024
AI_MODEL = os.environ.get("SP_CRON_SCRIPT_AI_MODEL", "synthwave-auto")
AI_TIMEOUT = int(os.environ.get("SP_CRON_SCRIPT_AI_TIMEOUT", "240"))

CODE_SUFFIXES = {
    ".py": "python", ".sh": "bash", ".bash": "bash", ".js": "javascript",
    ".mjs": "javascript", ".cjs": "javascript", ".ts": "typescript",
    ".rb": "ruby", ".pl": "perl", ".php": "php", ".sql": "sql",
    ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".md": "markdown",
    ".txt": "text", ".jq": "text", ".awk": "text",
}
# Data/config files a script references are shown, but only these code types
# are followed for further references.
FOLLOW_SUFFIXES = {".py", ".sh", ".bash", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php"}

_SENSITIVE_PARTS = {".ssh", ".gnupg", ".aws", ".kube", ".docker", "secrets", ".password-store"}
_SENSITIVE_NAME = re.compile(
    r"(^\.env($|\.)|\.env$|secret|token|password|passwd|credential|cookie|"
    r"\.pem$|\.key$|\.p12$|\.pfx$|id_rsa|id_ed25519|service[-_]?account|auth\.json$|"
    r"oauth|apikey|api[-_]key|hermes-webui-password)",
    re.I,
)

# Path-like tokens ending in a known code suffix: $HOME/x/y.py, ~/a.sh,
# ${HOME}/b.py, /abs/c.py, ./rel.py, plain name.py.
_PATH_TOKEN = re.compile(
    r"""(?P<p>(?:\$\{?HOME\}?|~|\.{1,2})?/?[A-Za-z0-9_.@+\-/]*[A-Za-z0-9_\-]\.(?:py|sh|bash|js|mjs|cjs|ts|rb|pl|php|sql|ya?ml|toml|jq|awk))(?![A-Za-z0-9_])"""
)
_PY_IMPORT = re.compile(r"^\s*(?:from\s+([A-Za-z_][\w.]*)\s+import|import\s+([A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)*))", re.M)
_SCRIPT_DIR_VAR = re.compile(r"(?:\$\{?(?:SCRIPT_DIR|DIR|HERE|BASEDIR|SCRIPTS_DIR|ROOT)\}?)/")


class ScriptError(Exception):
    def __init__(self, message: str, status: int = 400, reason: str = "bad_request"):
        super().__init__(message)
        self.status = status
        self.reason = reason


# ── access ─────────────────────────────────────────────────────────────────
def caller_is_admin(handler) -> bool:
    """cron:admin holders and bootstrap admins. Fails closed."""
    try:
        from api.cron_scope import _identity_for, CRON_ADMIN_PERMISSION
        from api.governance.enforce import identity_has_permission

        identity = _identity_for(handler)
        try:
            if identity_has_permission(identity, CRON_ADMIN_PERMISSION):
                return True
        except Exception:
            pass
        from api.ownership import identity_is_admin

        return bool(identity_is_admin(identity))
    except Exception:
        logger.warning("cron script admin check failed", exc_info=True)
        return False


def _caller_label(handler) -> str:
    try:
        from api.cron_scope import _identity_for, _identity_email

        return _identity_email(_identity_for(handler)) or "admin"
    except Exception:
        return "admin"


# ── job lookup ─────────────────────────────────────────────────────────────
def _store_homes() -> list[tuple[str, Path]]:
    try:
        from api import cron_bots

        return list(cron_bots.store_homes())
    except Exception:
        return [("default", HOME / ".hermes")]


def find_job(job_id: str) -> tuple[dict, str, Path]:
    """(job, store profile, store home) for ``job_id`` across all stores."""
    if not job_id or not isinstance(job_id, str):
        raise ScriptError("job_id required")
    for profile, home in _store_homes():
        path = Path(home) / "cron" / "jobs.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        rows = data.get("jobs") if isinstance(data, dict) else data
        for row in rows or []:
            if isinstance(row, dict) and str(row.get("id")) == job_id:
                return row, profile, Path(home)
    raise ScriptError("job not found", status=404, reason="not_found")


# ── path rules ─────────────────────────────────────────────────────────────
def is_sensitive(path: Path) -> bool:
    parts = set(path.parts)
    if parts & _SENSITIVE_PARTS:
        return True
    return bool(_SENSITIVE_NAME.search(path.name))


def _allowed(path: Path) -> bool:
    try:
        path.relative_to(HOME)
    except ValueError:
        return False
    if is_sensitive(path):
        return False
    if path.suffix.lower() not in CODE_SUFFIXES:
        return False
    return True


def _display(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(HOME))
    except ValueError:
        return str(path)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_entry(job: dict, home: Path) -> Path | None:
    raw = str(job.get("script") or "").strip()
    if not raw:
        return None
    p = Path(os.path.expanduser(raw))
    return (p if p.is_absolute() else (home / "scripts" / p)).resolve()


def _expand(token: str, base_dir: Path, scripts_dir: Path) -> list[Path]:
    tok = token.strip().strip("'\"")
    tok = re.sub(r"^\$\{?HOME\}?", str(HOME), tok)
    if tok.startswith("~/"):
        tok = str(HOME) + tok[1:]
    p = Path(tok)
    if p.is_absolute():
        return [p]
    return [base_dir / p, scripts_dir / p]


def find_references(path: Path, text: str, scripts_dir: Path) -> list[Path]:
    """Files ``text`` (the content of ``path``) points at that exist and may be shown."""
    base = path.parent
    found: list[Path] = []
    seen: set[Path] = set()

    def _add(cand: Path):
        try:
            c = cand.resolve()
        except Exception:
            return
        if c == path or c in seen or not c.is_file() or not _allowed(c):
            return
        seen.add(c)
        found.append(c)

    scan = _SCRIPT_DIR_VAR.sub("./", text)
    for m in _PATH_TOKEN.finditer(scan):
        tok = m.group("p")
        if "://" in scan[max(0, m.start() - 8):m.start()]:
            continue  # URL
        for cand in _expand(tok, base, scripts_dir):
            if cand.is_file():
                _add(cand)
                break
    if path.suffix == ".py":
        for m in _PY_IMPORT.finditer(text):
            names = [m.group(1)] if m.group(1) else [n.strip() for n in (m.group(2) or "").split(",")]
            for name in names:
                if not name:
                    continue
                rel = Path(*name.split("."))
                for root in (base, scripts_dir):
                    for cand in (root / rel.with_suffix(".py"), root / rel / "__init__.py"):
                        if cand.is_file():
                            _add(cand)
    return found


def _read(path: Path) -> tuple[bytes | None, str]:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None, "missing"
    if st.st_size > MAX_FILE_BYTES:
        return None, "too_large"
    try:
        data = path.read_bytes()
    except PermissionError:
        return None, "unreadable"
    if b"\x00" in data[:4096]:
        return None, "binary"
    return data, ""


def build_tree(job: dict, home: Path) -> dict:
    """Entry script(s) of ``job`` plus everything they reference, breadth first."""
    scripts_dir = (home / "scripts").resolve()
    roots: list[Path] = []
    entry = resolve_entry(job, home)
    if entry is not None:
        roots.append(entry)
    # Agent jobs: script paths named in the prompt count as entry points too.
    prompt = "" if job.get("no_agent") else str(job.get("prompt") or "")
    if prompt:
        for cand in find_references(HOME / "__prompt__.txt", prompt, scripts_dir):
            if cand not in roots:
                roots.append(cand)

    files: list[dict] = []
    index: dict[Path, dict] = {}
    queue: list[tuple[Path, int, str | None]] = [(r, 0, None) for r in roots]
    budget = INLINE_BUDGET
    while queue and len(files) < MAX_FILES:
        path, depth, parent = queue.pop(0)
        if path in index:
            if parent and parent not in index[path]["referenced_by"]:
                index[path]["referenced_by"].append(parent)
            continue
        entry_row = {
            "path": str(path), "display": _display(path), "depth": depth,
            "lang": CODE_SUFFIXES.get(path.suffix.lower(), "text"),
            "entry": depth == 0, "referenced_by": [parent] if parent else [],
            "refs": [], "editable": False, "status": "", "sha": "", "size": 0,
        }
        index[path] = entry_row
        files.append(entry_row)
        if is_sensitive(path) or path.suffix.lower() not in CODE_SUFFIXES:
            entry_row["status"] = "hidden"
            continue
        try:
            path.relative_to(HOME)
        except ValueError:
            entry_row["status"] = "outside_home"
            continue
        data, status = _read(path)
        if data is None:
            entry_row["status"] = status
            continue
        text = data.decode("utf-8", errors="replace")
        entry_row.update(sha=_sha(data), size=len(data), editable=os.access(path, os.W_OK))
        if len(data) <= budget:
            entry_row["content"] = text
            budget -= len(data)
        if depth < MAX_DEPTH and path.suffix.lower() in FOLLOW_SUFFIXES:
            for ref in find_references(path, text, scripts_dir):
                entry_row["refs"].append(str(ref))
                queue.append((ref, depth + 1, str(path)))
    return {
        "job_id": str(job.get("id") or ""),
        "job_name": str(job.get("name") or ""),
        "mode": "script" if job.get("no_agent") else "agent",
        "scripts_dir": _display(scripts_dir),
        "files": files,
        "truncated": bool(queue),
    }


def _tree_paths(job: dict, home: Path) -> set[str]:
    return {f["path"] for f in build_tree(job, home)["files"] if not f["status"]}


def _guard_path(job: dict, home: Path, raw: str) -> Path:
    if not raw:
        raise ScriptError("path required")
    path = Path(raw).resolve()
    if not _allowed(path):
        raise ScriptError("this file cannot be opened here", status=403, reason="path_not_allowed")
    if str(path) not in _tree_paths(job, home):
        raise ScriptError("file is not part of this task's scripts", status=403, reason="not_in_tree")
    return path


def read_file(job_id: str, raw_path: str) -> dict:
    job, _profile, home = find_job(job_id)
    path = _guard_path(job, home, raw_path)
    data, status = _read(path)
    if data is None:
        raise ScriptError(status or "unreadable", status=422, reason=status or "unreadable")
    return {"path": str(path), "display": _display(path), "sha": _sha(data),
            "content": data.decode("utf-8", errors="replace"),
            "lang": CODE_SUFFIXES.get(path.suffix.lower(), "text"),
            "editable": os.access(path, os.W_OK)}


# ── checks and save ────────────────────────────────────────────────────────
def syntax_check(path: Path, content: str) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".py":
        try:
            compile(content, str(path), "exec")
            return {"ok": True, "tool": "python compile"}
        except SyntaxError as exc:
            return {"ok": False, "tool": "python compile",
                    "message": f"line {exc.lineno}: {exc.msg}"}
    if suffix in (".sh", ".bash"):
        with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False) as fh:
            fh.write(content)
            tmp = fh.name
        try:
            res = subprocess.run(["bash", "-n", tmp], capture_output=True, text=True, timeout=15)
            msg = (res.stderr or "").replace(tmp, path.name).strip()
            return {"ok": res.returncode == 0, "tool": "bash -n", "message": msg}
        except Exception as exc:
            return {"ok": True, "tool": "bash -n", "message": f"check skipped: {exc}"}
        finally:
            os.unlink(tmp)
    if suffix in (".js", ".mjs", ".cjs") and shutil.which("node"):
        with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False) as fh:
            fh.write(content)
            tmp = fh.name
        try:
            res = subprocess.run(["node", "--check", tmp], capture_output=True, text=True, timeout=15)
            msg = (res.stderr or "").replace(tmp, path.name).strip()
            return {"ok": res.returncode == 0, "tool": "node --check", "message": msg[:800]}
        except Exception as exc:
            return {"ok": True, "tool": "node --check", "message": f"check skipped: {exc}"}
        finally:
            os.unlink(tmp)
    if suffix == ".json":
        try:
            json.loads(content)
            return {"ok": True, "tool": "json"}
        except ValueError as exc:
            return {"ok": False, "tool": "json", "message": str(exc)}
    return {"ok": True, "tool": "none"}


def save_file(job_id: str, raw_path: str, content: str, expected_sha: str,
              *, actor: str, force: bool = False) -> dict:
    if not isinstance(content, str):
        raise ScriptError("content required")
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise ScriptError("file too large", reason="too_large")
    job, _profile, home = find_job(job_id)
    path = _guard_path(job, home, raw_path)
    current = path.read_bytes()
    if expected_sha and _sha(current) != expected_sha:
        raise ScriptError("the file changed on the server since you opened it; reload first",
                          status=409, reason="conflict")
    check = syntax_check(path, content)
    if not check.get("ok") and not force:
        return {"saved": False, "check": check}
    new_bytes = content.encode("utf-8")
    if new_bytes == current:
        return {"saved": False, "unchanged": True, "check": check, "sha": _sha(current)}
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_ROOT / stamp / path.relative_to(HOME)
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup)
    mode = path.stat().st_mode
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(new_bytes)
        os.chmod(tmp, mode & 0o7777)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    _audit({"at": _dt.datetime.now().isoformat(timespec="seconds"), "actor": actor,
            "job_id": job_id, "path": str(path), "backup": str(backup),
            "old_sha": _sha(current), "new_sha": _sha(new_bytes), "forced": bool(force and not check.get("ok"))})
    return {"saved": True, "sha": _sha(new_bytes), "backup": _display(backup), "check": check}


def _audit(row: dict) -> None:
    try:
        BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
        with (BACKUP_ROOT / "audit.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception:
        logger.warning("cron script audit write failed", exc_info=True)


# ── AI revision ────────────────────────────────────────────────────────────
_AI_SYSTEM = (
    "You revise one file of a scheduled automation that runs unattended on a Linux server "
    "(Synthwave SynthPulse). You get the task, the file to change, the current content and, "
    "for context only, the files it calls or is called by. Make exactly the change asked, "
    "keep everything else byte-for-byte the same (style, comments, shebang, paths, env vars), "
    "never invent credentials, never add network sends to new recipients, never remove "
    "safety checks, dry-run flags, state or dedupe logic unless explicitly asked. "
    "Reply in this exact format and nothing else:\n"
    "SUMMARY: <one or two sentences in the user's language on what you changed and any risk>\n"
    "```file\n<the complete new file content>\n```"
)


def _omniroute_key() -> str:
    try:
        from api.value_tracking import _omniroute_key as _k

        return _k()
    except Exception:
        return os.environ.get("OMNIROUTE_API_KEY", "")


def _call_model(system: str, user: str) -> str:
    body = json.dumps({"model": AI_MODEL, "temperature": 0.1, "stream": False, "max_tokens": 32000,
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": user}]}).encode()
    headers = {"Content-Type": "application/json"}
    key = _omniroute_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    url = os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128/v1/chat/completions")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers),
                                    timeout=AI_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
    except Exception as exc:
        raise ScriptError(f"model call failed: {exc}", status=502, reason="model_failed")
    text = ""
    try:
        if raw.startswith("{"):
            text = json.loads(raw)["choices"][0]["message"]["content"] or ""
        else:
            for line in raw.splitlines():
                if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
                    chunk = json.loads(line[5:].strip())
                    for choice in chunk.get("choices") or []:
                        text += (choice.get("delta") or {}).get("content") or ""
    except (ValueError, KeyError, IndexError, TypeError):
        raise ScriptError("model returned an unreadable answer", status=502, reason="model_failed")
    return text


def parse_ai_answer(text: str) -> tuple[str, str]:
    summary = ""
    m = re.search(r"SUMMARY:\s*(.+?)(?:\n```|\Z)", text, re.S)
    if m:
        summary = m.group(1).strip()
    fence = re.search(r"```[A-Za-z0-9_+-]*\n(.*)\n```", text, re.S)
    if not fence:
        raise ScriptError("the model did not return a complete file; try a more specific instruction",
                          status=502, reason="model_no_file")
    return summary, fence.group(1)


def ai_revise(job_id: str, raw_path: str, instruction: str, content: str | None) -> dict:
    instruction = (instruction or "").strip()
    if not instruction:
        raise ScriptError("instruction required")
    job, _profile, home = find_job(job_id)
    path = _guard_path(job, home, raw_path)
    current = content if isinstance(content, str) else path.read_text(encoding="utf-8", errors="replace")
    tree = build_tree(job, home)
    ctx_parts = []
    budget = AI_CONTEXT_BUDGET
    me = next((f for f in tree["files"] if f["path"] == str(path)), None)
    related = set((me or {}).get("refs") or []) | set((me or {}).get("referenced_by") or [])
    for f in tree["files"]:
        if f["path"] == str(path) or f["path"] not in related or f["status"]:
            continue
        body = f.get("content")
        if body is None:
            continue
        snippet = body if len(body) <= budget else body[:budget] + "\n... (truncated)"
        budget -= len(snippet)
        ctx_parts.append(f"--- {f['display']} ---\n{snippet}")
        if budget <= 0:
            break
    user = (
        f"Task: {tree['job_name']} (mode: {tree['mode']}, schedule: "
        f"{(job.get('schedule') or {}).get('display') or job.get('schedule_display') or ''})\n"
        f"File to change: {_display(path)}\n\n"
        f"Instruction:\n{instruction}\n\n"
        f"Current content of {path.name}:\n```\n{current}\n```\n\n"
        + ("Related files (context only, do not output them):\n" + "\n\n".join(ctx_parts) if ctx_parts else "")
    )
    summary, new = parse_ai_answer(_call_model(_AI_SYSTEM, user))
    if current.endswith("\n") and not new.endswith("\n"):
        new += "\n"
    return {"path": str(path), "summary": summary, "content": new,
            "check": syntax_check(path, new), "model": AI_MODEL}


# ── route glue ─────────────────────────────────────────────────────────────
def _deny(handler, j):
    return j(handler, {"error": "Only admins can view or edit task scripts.", "reason": "cron_admin"}, status=403)


def _err(handler, j, exc: ScriptError):
    return j(handler, {"error": str(exc), "reason": exc.reason}, status=exc.status)


def handle_get(handler, parsed, j) -> bool:
    from urllib.parse import parse_qs

    if not caller_is_admin(handler):
        return _deny(handler, j)
    q = parse_qs(parsed.query or "")
    job_id = q.get("job_id", [""])[0]
    try:
        if parsed.path == "/api/crons/script/file":
            return j(handler, read_file(job_id, q.get("path", [""])[0]))
        job, _profile, home = find_job(job_id)
        return j(handler, build_tree(job, home))
    except ScriptError as exc:
        return _err(handler, j, exc)


def handle_post(handler, parsed, body, j) -> bool:
    if not caller_is_admin(handler):
        return _deny(handler, j)
    body = body if isinstance(body, dict) else {}
    job_id = str(body.get("job_id") or "")
    try:
        if parsed.path == "/api/crons/script/save":
            return j(handler, save_file(job_id, str(body.get("path") or ""), body.get("content"),
                                        str(body.get("sha") or ""), actor=_caller_label(handler),
                                        force=bool(body.get("force"))))
        if parsed.path == "/api/crons/script/ai":
            return j(handler, ai_revise(job_id, str(body.get("path") or ""),
                                        str(body.get("instruction") or ""), body.get("content")))
        if parsed.path == "/api/crons/script/check":
            job, _profile, home = find_job(job_id)
            path = _guard_path(job, home, str(body.get("path") or ""))
            return j(handler, syntax_check(path, str(body.get("content") or "")))
    except ScriptError as exc:
        return _err(handler, j, exc)
    return j(handler, {"error": "not found"}, status=404)
