"""Private DeerFlow gateway. The sandbox only reaches the local model relay."""

import os
import secrets
import json
import subprocess
import time
from pathlib import Path
from dotenv import dotenv_values

home = Path.home()
source = Path(__file__).resolve().parent
app = home / ".local/share/synthpulse/deerflow-f253710/backend"
python = app / ".venv/bin/python"
base = python.readlink().parents[1]
state = home / ".local/state/synthpulse-deerflow"
runtime = Path(os.environ["RUNTIME_DIRECTORY"])
os.umask(0o077)
for folder in (state, state / "db", state / "home"):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
config = (source / "gateway.yaml").read_text()
if not (state / "registered").exists():
    config = config.replace("allow_registration: false", "allow_registration: true")
(state / "config.yaml").write_text(config)
(state / "extensions.json").write_text('{"mcpServers":{},"skills":{}}')
key = dotenv_values(home / ".hermes/.env", interpolate=False).get("OMNIROUTE_API_KEY")
if not key:
    raise SystemExit("Local model credential missing")
relay = runtime / "model.sock"
for path in (relay, runtime / "api.sock"):
    path.unlink(missing_ok=True)
token = secrets.token_urlsafe(32)
repo = source.parents[1]
proxy = subprocess.Popen(
    [str(repo / ".venv/bin/python"), "-m", "api.swarm_meter", str(relay)],
    cwd=repo,
    stdin=subprocess.PIPE,
)
proxy.stdin.write((json.dumps([token, key]) + "\n").encode())
proxy.stdin.close()
for _ in range(100):
    if relay.is_socket():
        break
    time.sleep(0.02)
else:
    raise SystemExit("Model relay offline")
# No host network namespace, host credentials directory, workspaces or shell tools.
# Only this gateway's process tree has an internal TCP listener.
args = [
    "/usr/bin/bwrap",
    "--unshare-all",
    "--die-with-parent",
    "--new-session",
    "--ro-bind",
    "/usr",
    "/usr",
    "--symlink",
    "usr/bin",
    "/bin",
    "--symlink",
    "usr/lib",
    "/lib",
    "--ro-bind",
    str(base),
    str(base),
    "--ro-bind",
    str(app),
    str(app),
    "--ro-bind",
    "/etc/ssl",
    "/etc/ssl",
    "--ro-bind",
    "/etc/passwd",
    "/etc/passwd",
    "--ro-bind",
    "/etc/group",
    "/etc/group",
    "--bind",
    str(state),
    "/state",
    "--bind",
    str(runtime),
    "/run/df",
    "--ro-bind",
    str(source / "runtime.py"),
    "/runtime.py",
    "--dev",
    "/dev",
    "--proc",
    "/proc",
    "--tmpfs",
    "/tmp",
    "--chdir",
    str(app),
    "/bin/sh",
    "-ec",
    "socat TCP-LISTEN:20128,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/run/df/model.sock & "
    'exec "$1" -B /runtime.py',
    "runner",
    str(python),
]
env = dict(
    PYTHONPATH=str(app),
    HOME="/state/home",
    PATH="/usr/bin:/bin",
    LANG="C.UTF-8",
    HF_HUB_OFFLINE="1",
    OTEL_SDK_DISABLED="true",
    DEER_FLOW_CONFIG_PATH="/state/config.yaml",
    DEER_FLOW_HOME="/state/home",
    DEER_FLOW_EXTENSIONS_CONFIG_PATH="/state/extensions.json",
    OMNIROUTE_API_KEY=token,
    PYTHONUNBUFFERED="1",
    GATEWAY_HOST="127.0.0.1",
)
os.execve(args[0], args, env)
