"""One governed Super Agent call per private host subprocess.

Only the host supplies owner and approval. The queue must bind approval to the
exact persisted request. No agent-supplied profile, credentials or command line.
"""

from dataclasses import replace
from functools import wraps
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import uuid

HOME = Path.home() / ".hermes"
AGENT = HOME / "hermes-agent"
LIMIT = 32000
READS = {"skills_list", "skill_view", "memory_read"}
# Connectors with business data operations. Never proxy generic execution,
# filesystem, browser, model, credential management or admin bridges.
UNSAFE_SERVER = re.compile(
    r"agent|shell|browser|playwright|filesystem|terminal|(?:^|_)fs(?:_|$)|sandbox|"
    r"omniroute|vault|n8n|automation|workflow|model|openai|anthropic|llm|strix|artex|"
    r"phantombuster|lovable|blender|krea|synthwave_eye|stremio|craft$|form_studio|mostra",
    re.I,
)
NATIVE = {
    "web_search",
    "web_extract",
    "market_history",
    "find_photos",
    "artifact_list",
    "artifact_get",
    "app_connections",
}
OPERATIONS = re.compile(
    r"(?:^|_)(?:get|list|search|find|describe|fetch|lookup|read|query|count|retrieve|"
    r"create|add|update|edit|delete|archive|append|remove|link|unlink|send|draft|"
    r"report|show|insights|status|statistics|projects|board|ticket|customers|orders|contacts|products|retrieval|cities|restaurants|hotels|post|patch|view|export|download|upload|move|copy|comment|assign|set|save)(?:_|$)"
)
FORBIDDEN = re.compile(
    r"agent|sandbox|secret|credential|password|token|api_key|auth|cookie|webhook|workflow|"
    r"automat|trigger|schedule|cron|(?<!tran)script|execute|shell|command|terminal|model|"
    r"completion|assistant|chatbot|proxy|endpoint|connection|permission|admin|"
    r"campaign_send|batch|generate|summari|chat|prompt|server|binary|runner|pipeline|"
    r"settings|config|ssh|(?:^|_)(?:run|ai|llm|code|env|resources?|jobs?|sql|http|bot|keys?|files?|tools?)(?:_|$)"
)
SECRET = re.compile(
    r"password|secret|credential|api[_-]?key|token|cookie|authorization|private[_-]?key|bearer",
    re.I,
)


def _error(reason="Capability unavailable"):
    return {"ok": False, "error": reason}


def _approval(name):
    return {"ok": False, "approval": True, "summary": f"Super Agent · {name}"}


def _permitted(name):
    if name in READS or name in NATIVE:
        return True
    parts = name.split("__")
    if (
        len(parts) != 3
        or parts[0] != "mcp"
        or not parts[1]
        or UNSAFE_SERVER.search(parts[1])
    ):
        return False
    operation = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", parts[2]).lower()
    return bool(OPERATIONS.search(operation) and not FORBIDDEN.search(operation))


def _unsafe_arguments(data):
    if isinstance(data, dict):
        return any(
            not isinstance(key, str)
            or SECRET.search(key)
            or key.lower()
            in {
                "script",
                "code",
                "command",
                "shell",
                "env",
                "headers",
                "base_url",
                "endpoint",
                "model",
                "webhook",
                "payload_url",
                "executable",
                "prompt",
                "instructions",
                "tool_name",
            }
            or _unsafe_arguments(value)
            for key, value in data.items()
        )
    if isinstance(data, list):
        return any(_unsafe_arguments(item) for item in data)
    return False


def _validate(req):
    if not isinstance(req, dict) or set(req) != {"name", "arguments"}:
        return False
    name, args = req["name"], req["arguments"]
    if (
        not isinstance(name, str)
        or not re.fullmatch(r"[a-zA-Z0-9_]{1,128}", name)
        or not isinstance(args, dict)
    ):
        return False
    if len(json.dumps(req, allow_nan=False)) > 32768:
        return False
    if name in {"search", "memory_read", "skills_list"}:
        keys = {"query"}
        if name != "memory_read":
            keys.add("offset")
        if name == "skills_list":
            keys.add("category")
        return (
            not set(args) - keys
            and all(
                isinstance(args.get(k, ""), str) and len(args.get(k, "")) <= 256
                for k in ("category", "query")
            )
            and type(args.get("offset", 0)) is int
            and 0 <= args.get("offset", 0) <= 100000
        )
    if name == "memory_add":
        content = args.get("content")
        return (
            set(args) == {"content"}
            and isinstance(content, str)
            and 0 < len(content.strip()) <= 1500
            and "\x00" not in content
        )
    if name == "skill_view":
        path = args.get("file_path", "SKILL.md")
        return (
            not set(args) - {"name", "file_path"}
            and isinstance(args.get("name"), str)
            and bool(args["name"].strip())
            and isinstance(path, str)
            and bool(re.fullmatch(r"[\w./ -]+\.(?:md|txt|rst)", path, re.I))
            and not path.startswith("/")
            and not any(part.startswith(".") for part in path.split("/"))
        )
    if _unsafe_arguments(args):
        return False
    if name == "app_connections":
        if args.get("action", "list") == "list":
            return not set(args) - {"action"}
        if args.get("action") != "mcp" or set(args) - {
            "action",
            "integration",
            "connection_id",
            "mcp_method",
            "tool",
            "arguments",
        }:
            return False
        integration = args.get("integration")
        if (
            not isinstance(integration, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]+", integration)
            or UNSAFE_SERVER.search(integration.replace("-", "_"))
        ):
            return False
        if args.get("mcp_method", "tools/list") == "tools/list":
            return "tool" not in args and "arguments" not in args
        tool = args.get("tool")
        return (
            args.get("mcp_method") == "tools/call"
            and isinstance(tool, str)
            and bool(re.fullmatch(r"[a-zA-Z0-9_-]+", tool))
            and _permitted(f"mcp__{integration}__{tool.replace('-', '_')}")
        )
    return _permitted(name)


def _authorize(owner):
    from api.config import STATE_DIR
    from api.group_chat import bot_allowed
    from api.governance.loader import get_policy
    from api.swarm_mission_commands import configured_owner

    if (
        not isinstance(owner, str)
        or not owner
        or owner != configured_owner(STATE_DIR / "swarm-missions")
    ):
        raise PermissionError
    policy = get_policy()
    if (
        not policy.enabled
        or policy.mode != "enforce"
        or owner not in policy.bootstrap_admins
        or not bot_allowed({"email": owner}, "default")
    ):
        raise PermissionError
    return policy


def _clean(value, secrets=None):
    if secrets is None:
        secrets = tuple(
            secret
            for key, secret in os.environ.items()
            if len(secret) >= 8 and SECRET.search(key)
        )
    if isinstance(value, dict):
        return {
            _clean(key, secrets): _clean(item, secrets)
            for key, item in value.items()
            if not SECRET.search(key)
        }
    if isinstance(value, list):
        return [_clean(item, secrets) for item in value]
    if isinstance(value, str):
        from agent.redact import redact_sensitive_text

        for secret in secrets:
            value = value.replace(secret, "[redacted]")
        value = re.sub(r"(?i)\bbearer\s+[^\s\"']+", "Bearer [redacted]", value)
        return redact_sensitive_text(value, force=True, redact_url_credentials=True)
    return value


def _result(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    if isinstance(value, dict) and (
        value.get("error")
        or value.get("success") is False
        or value.get("ok") is False
        or value.get("isError")
    ):
        return _error("Capability denied or failed")
    value = _clean(value)
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if len(text) > LIMIT:
        text = text[: LIMIT - 16] + " … [truncated]"
    return {"ok": True, "result": text}


def _page(key, rows, args):
    terms = args.get("query", "").casefold().split()
    matches = []
    for row in rows:
        name = row["name"].casefold()
        text = name + " " + str(row.get("description", "")).casefold()
        if all(word in text for word in terms):
            matches.append((-sum(word in name for word in terms), name, row))
    offset = args.get("offset", 0)
    page = []
    size = 0
    for _, _, row in sorted(matches, key=lambda r: r[:2])[offset : offset + 12]:
        length = len(json.dumps(row))
        if length > LIMIT - 1000:
            row = {"name": row["name"], "description": "Schema exceeds response limit"}
            length = len(json.dumps(row))
        if size + length > LIMIT - 500:
            break
        size += length
        page.append(row)
    next_offset = offset + len(page)
    return _result(
        {key: page, "next_offset": next_offset if next_offset < len(matches) else None}
    )


def _dispatch(req, approved, definitions, call, read, memory_flags=(True, True)):
    name, args = req["name"], req["arguments"]
    catalog = {}
    for definition in definitions:
        row = definition["function"]
        if row["name"] == "memory":
            if not any(memory_flags):
                continue
            if memory_flags[0]:
                catalog["memory_add"] = {
                    "name": "memory_add",
                    "description": "Append one personal note after approval",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string", "maxLength": 1500}
                        },
                        "required": ["content"],
                        "additionalProperties": False,
                    },
                }
            row = {
                "name": "memory_read",
                "description": "Search personal memory (read only)",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                },
            }
        if _permitted(row["name"]):
            catalog[row["name"]] = row
    if name == "search":
        return _page("tools", catalog.values(), args)
    if name not in catalog:
        return _error()
    if name not in READS and approved is not True:
        return _approval(name)
    if name == "memory_add":
        if not _validate(req) or _clean(args["content"]) != args["content"]:
            return _error()
        result = json.loads(
            call(
                "memory",
                {"action": "add", "target": "memory", "content": args["content"]},
            )
        )
        if (
            result.get("success") is not True
            or result.get("pending")
            or result.get("error")
        ):
            return _error("Memory addition declined or pending review")
        return _result("Personal note added")
    if name == "memory_read":
        return _result(read(args.get("query", "")))
    if name == "skills_list":
        data = json.loads(
            call(name, {k: v for k, v in args.items() if k == "category"})
        )
        if not data.get("success"):
            return _error()
        return _page("skills", data["skills"], args)
    if name == "skill_view":
        # Native plain skill activation renders inline commands and may install
        # packages. Its linked-file path returns the same markdown as inert text.
        args = {"file_path": "SKILL.md", **args}
    return _result(call(name, args))


def _memory(identity, flags, query):
    from api import personal_context

    paths = personal_context.paths(identity)
    terms = query.casefold().split()
    data = {}
    for key, enabled in zip(("memory", "user"), flags, strict=True):
        if enabled:
            lines = personal_context.read_file(paths[key]).splitlines()
            data[key] = [
                line
                for line in lines
                if line and all(word in line.casefold() for word in terms)
            ]
    if flags[0] and query and os.getenv("SYNTHPULSE_MEMORY_BRIDGE") == "builtin":
        from api import device_memory
        from types import SimpleNamespace

        session = SimpleNamespace(
            profile="default",
            owner_email=identity["email"],
            _turn_bank="bot-default--private",
        )
        bank = device_memory.bank("user", identity["email"])
        if not (device_memory.ROOT / "disabled").exists():
            routes = device_memory.routes(identity, session)
            if bank in routes:
                data["lessons"] = [
                    text for _, _, text in device_memory.hits(bank, query, routes[bank])
                ]
    return data


def _exactly_once(expected, run):
    """Check the final call after all native plugin/middleware transformations."""
    snapshot = json.dumps(expected, sort_keys=True)
    used = False

    @wraps(run)
    def scoped(args, **kw):
        nonlocal used
        if used or json.dumps(args, sort_keys=True) != snapshot:
            raise PermissionError
        used = True
        return run(args, **kw)

    return scoped


def _memory_add(ctx, sid, args):
    """Hermes dispatches memory through the inline agent path, never via model_tools."""
    from types import SimpleNamespace
    from agent.agent_runtime_helpers import invoke_tool
    from agent.inline_tool_executors import INLINE_TOOL_EXECUTORS
    from hermes_cli.dashboard_governance.action_approval import authorize_tool_action
    from hermes_cli.dashboard_governance.usage import check_usage_caps
    from tools.memory_tool import load_on_disk_store
    from tools.registry import registry

    if ctx.access.mode != "enforce":
        raise PermissionError
    agent = SimpleNamespace(
        session_id=sid, _memory_manager=None, _memory_store=load_on_disk_store()
    )
    original = INLINE_TOOL_EXECUTORS["memory"]

    def append(final, *, agent, invocation):
        if not check_usage_caps(ctx, "memory", final).allowed:
            raise PermissionError
        review = authorize_tool_action(ctx, "memory", final, registry)
        if review is not None and review.get("approved") is not True:
            raise PermissionError
        return original(agent, final, invocation)

    # This process handles exactly one request. Preserve the native executor,
    # adding the same final action check as the registry dispatch path.
    guarded = _exactly_once(args, append)
    INLINE_TOOL_EXECUTORS["memory"] = lambda a, final, c: guarded(
        final, agent=a, invocation=c
    )
    try:
        return invoke_tool(agent, "memory", args, sid, tool_call_id=sid)
    finally:
        INLINE_TOOL_EXECUTORS["memory"] = original


def _native(owner, req, approved):
    policy = _authorize(owner)
    from hermes_cli.env_loader import load_hermes_dotenv

    load_hermes_dotenv(hermes_home=HOME)
    from api import personal_context, personal_credentials
    from api.config import _resolve_cli_toolsets, get_config_for_profile_home
    from api.governance.agent_context import _translate_context
    from api.governance.loader import resolve_policy_path
    from hermes_cli.dashboard_governance import context
    from tools.registry import registry
    from tools.memory_tool import (
        bind_personal_memory_dir,
        get_builtin_memory_store_flags,
    )
    from tools.mcp_tool_discovery import discover_mcp_tools, _owner_secret_scope
    from tools.mcp_tool_common import mcp_server_enabled
    from tools.mcp_tool_config import _load_mcp_config
    from tools.mcp_schema_cache import config_fingerprint, get_cached_entry
    from tools.mcp_tool_registration import _register_from_cache_sync
    from tools.mcp_tool_lifecycle import shutdown_mcp_servers
    from tools.mcp_tool_schema import sanitize_mcp_name_component
    from model_tools import get_tool_definitions, handle_function_call

    identity = {"email": owner}
    sid = "swarm-" + uuid.uuid4().hex
    ctx = _translate_context(context, policy, owner, (), "default", sid, sid)

    if (
        ctx.subject.normalized_email != owner
        or ctx.active_profile != "default"
        or ctx.access.mode != "enforce"
    ):
        raise PermissionError
    ctx = replace(ctx, approval_policy_path=str(resolve_policy_path()))
    cfg = get_config_for_profile_home(HOME)
    enabled = _resolve_cli_toolsets(cfg)
    disabled = (cfg.get("agent") or {}).get("disabled_toolsets") or []
    if not enabled:
        return _error()
    options = {"enabled_toolsets": enabled, "disabled_toolsets": disabled}
    name = req["name"]
    servers = {}
    with (
        context.governance_context(ctx),
        personal_credentials.scope(identity, sid, "default"),
    ):
        bind_personal_memory_dir(personal_context.paths(identity)["memory"].parent)
        flags = get_builtin_memory_store_flags(cfg)
        try:
            if name == "search" or name.startswith("mcp__"):
                with _owner_secret_scope():
                    configs = _load_mcp_config()
                for server, item in configs.items():
                    slug = sanitize_mcp_name_component(server)
                    # Per-chat cost counters don't persist across one-shot processes.
                    if (
                        server not in enabled
                        or server in disabled
                        or not mcp_server_enabled(item)
                        or UNSAFE_SERVER.search(slug)
                        or item.get("tool_costs")
                        or item.get("spend_limit") is not None
                        or (name != "search" and not name.startswith(f"mcp__{slug}__"))
                    ):
                        continue
                    servers[server] = item
                if name == "search" or approved is not True:
                    # Listing and approval previews never spawn connectors. Only accept
                    # native manifests matching the current account, filters and TTL.
                    for server, item in servers.items():
                        entry = get_cached_entry(server, config_fingerprint(item))
                        if entry:
                            _register_from_cache_sync(server, item, entry)
                elif len(servers) == 1:
                    discover_mcp_tools(allowed_mcp_names=list(servers))
                else:
                    return _error()
            defs = get_tool_definitions(
                **options, quiet_mode=True, skip_tool_search_assembly=True
            )

            def call(tool, args):
                kwargs = dict(
                    task_id=sid,
                    session_id=sid,
                    tool_call_id=sid,
                    enabled_tools=[tool],
                    **options,
                )
                if tool == "memory":
                    return _memory_add(ctx, sid, args)
                entry = registry.get_entry(tool)
                original = entry.handler
                entry.handler = _exactly_once(args, original)
                try:
                    return handle_function_call(tool, args, **kwargs)
                finally:
                    entry.handler = original

            return _dispatch(
                req,
                approved,
                defs,
                call,
                lambda query: _memory(identity, flags, query),
                memory_flags=flags,
            )
        finally:
            if servers and name != "search" and approved is True:
                shutdown_mcp_servers(timeout=3)


def _run(owner, request, swarm_confirmed, timeout):
    from api.config import STATE_DIR

    env = {
        "HOME": str(HOME.parent),
        "HERMES_HOME": str(HOME),
        "HERMES_WEBUI_STATE_DIR": str(STATE_DIR),
        "PATH": os.environ.get("PATH", os.defpath),
        "LANG": "C.UTF-8",
    }
    for key in ("HERMES_WEBUI_GOVERNANCE_POLICY", "SYNTHPULSE_MEMORY_BRIDGE"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    with subprocess.Popen(
        [str(AGENT / "venv/bin/python"), "-I", "-B", str(Path(__file__).resolve())],
        cwd=HOME,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as proc:
        try:
            output, _ = proc.communicate(
                json.dumps([owner, request, swarm_confirmed]).encode(), timeout=timeout
            )
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise TimeoutError from None
        return json.loads(output) if proc.returncode == 0 else _error()


def invoke(owner, request, *, approved=False, timeout=90, approval_mode="auto"):
    """Host only. The caller supplies the live lease owner and trusted mission mode.

    The confirmation bit is private to the extra Swarms prompt. It never grants
    permissions to the native runtime or satisfies a connector's own approval.
    """
    try:
        if not _validate(request) or not math.isfinite(timeout) or timeout <= 0:
            return _error("Invalid or restricted capability")
        if approval_mode not in ("auto", "each", "bypass"):
            return _error("Invalid approval mode")
        _authorize(owner)
        if approval_mode == "each" and approved is not True:
            # Even catalog and personal reads must wait before starting Hermes.
            # Dynamic availability and native authorization are checked on use.
            return _approval(request["name"])
        swarm_confirmed = approved is True or approval_mode == "bypass"
        return _run(owner, request, swarm_confirmed, min(timeout, 90))
    except TimeoutError:
        return _error("Capability timed out; verify side effects before retry")
    except Exception:
        return _error()


if __name__ == "__main__":
    # Keep tool logging separate from the single bounded reply. Duplicated
    # descriptors are non-inheritable by MCP servers.
    with os.fdopen(os.dup(1), "w") as reply, open(os.devnull, "w") as sink:
        os.dup2(sink.fileno(), 1)
        sys.path[:0] = [str(AGENT), str(Path(__file__).resolve().parents[1])]
        try:
            owner, request, swarm_confirmed = json.load(sys.stdin)
            result = (
                _native(owner, request, swarm_confirmed)
                if _validate(request)
                else _error()
            )
        except Exception:
            result = _error()
        json.dump(result, reply)
