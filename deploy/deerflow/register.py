"""One-time owner bootstrap via the isolated gateway's private Unix socket."""

import json
import os
from pathlib import Path
import secrets
import httpx

os.umask(0o077)
folder = Path.home() / ".hermes/webui/swarm-missions"
state = Path.home() / ".local/state/synthpulse-deerflow"
endpoint = Path(os.environ["XDG_RUNTIME_DIR"]) / "synthpulse-deerflow/api.sock"
config = folder / "deerflow.json"
if config.exists() or (state / "registered").exists():
    raise SystemExit("Engine already provisioned")
owner = json.loads((folder / "owner.json").read_text())["owner"]
password = folder / "deerflow.local"
if not password.exists():
    with password.open("x") as f:
        f.write(secrets.token_urlsafe(34))
with httpx.Client(
    base_url="http://localhost",
    transport=httpx.HTTPTransport(uds=str(endpoint)),
    timeout=15,
    trust_env=False,
) as client:
    creds = {"email": owner, "password": password.read_text()}
    result = client.post("/api/v1/auth/register", json=creds)
    if result.status_code == 400:
        result = client.post("/api/v1/auth/login/local", json=creds)
    result.raise_for_status()
    reply = client.post(
        "/api/v1/auth/pats",
        headers={"X-CSRF-Token": client.cookies["csrf_token"]},
        json={
            "name": "SynthPulse missions",
            "scopes": [
                "threads:read",
                "threads:write",
                "runs:create",
                "runs:read",
                "runs:cancel",
            ],
        },
    )
    reply.raise_for_status()
    with config.open("x") as f:
        json.dump({owner: {"socket": str(endpoint), "token": reply.json()["token"]}}, f)
    (state / "registered").touch(mode=0o600)
    print("Owner binding created")
