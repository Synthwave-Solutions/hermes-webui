# OpenCode in Swarms

The read-only OpenCode source inspects the active profile’s most recent 100 Hermes OpenCode job manifests. It accepts a job only when the authenticated email matches its owner. No team or admin grant bypasses this check. Anonymous and synthetic auth-disabled identities receive no rows.

A runner is live when the PID in an OpenCode slot belongs to the runner for that exact job directory. A missing result alone means unknown. A ready result with a failing exit or test code is failed. The runner reports steps, so the dashboard leaves the tool count empty. It never exports task text, patches, filenames, questions, session IDs or chat contents.

## Optional local CLI history

Bind an exclusively owned local CLI store to a verified email with the WebUI service environment variable `SYNTHPULSE_OPENCODE_OWNER_EMAIL`. Leave it unset on shared hosts. This binding also covers default-profile job manifests that do not identify their owner. Explicitly owned jobs always retain their own attribution. Only the default profile outside isolated mode can use this binding. Unset the variable and restart the service to revoke the mapping.

The source opens the host’s default OpenCode SQLite database in read-only mode. It displays the latest 200 child records grouped by parent. It prefers the v2 session table over the legacy table to avoid counting migrated records twice. A stored busy timestamp by itself cannot prove a session is still running. Unknown and historical rows must not count as active.

Run `./scripts/test.sh tests/test_swarm_opencode.py` from the repository root.


## Managed OpenCode work

OpenCode tasks launched from Missions use a disposable standalone workspace with native permissions denied. The shared model relay supplies the optional Super Agent tool, reserves internal usage and applies owner steering. Managed child agents are separate leased tasks. Historical records and unrelated CLI sessions remain read-only.
