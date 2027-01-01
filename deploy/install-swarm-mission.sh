#!/bin/bash
# Install in the signed-in host owner's default Hermes profile.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
[[ "$PWD" == "$HOME/hermes-webui" ]]
[[ "${1:-}" =~ ^[[:alnum:]._%+-]+@[[:alnum:].-]+$ ]] || exit 2
state="$HOME/.hermes/webui/swarm-missions"
plugin="$HOME/.hermes/plugins/swarm-mission"
install -d -m700 "$state" "$plugin"
python3 - "$state" "${1,,}" <<'PY'
from pathlib import Path
import json,sys
folder=Path(sys.argv[1])
owner=sys.argv[2]
p=folder/'owner.json'
if p.exists() and json.loads(p.read_text())!={'owner':owner}:
    raise SystemExit('Existing private owner differs')
p.write_text(json.dumps({'owner':owner}))
(folder/'worker.env').write_text('MISSION_OWNER='+owner+'\n')
PY
install -m600 plugins/swarm-mission/{__init__.py,plugin.yaml} api/swarm_{missions,mission_commands,controls}.py "$plugin/"
for skill in swarm-mission swarm-start swarm-schedule; do
    install -Dm600 "skills/$skill/SKILL.md" "$HOME/.hermes/skills/$skill/SKILL.md"
done
install -Dm600 deploy/synthpulse-missions.service "$HOME/.config/systemd/user/synthpulse-missions.service"
systemctl --user daemon-reload
systemctl --user enable --now synthpulse-missions.service
