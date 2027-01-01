# PlainBoard on the Swarms dashboard

This optional HQ source uses the existing local PlainBoard client. The only write on the wire is the bridge's normal sign-in to obtain its session cookie. The adapter only requests projects, active runs, tasks and agent labels. It has no project or ticket mutation endpoints.

## Access

The route checks the current authenticated interactive identity against the organisation view on every read. Only an HQ platform administrator can use the existing Super Agent account. A normal user, department lead or organisation administrator has no implicit access. Device tokens, automation tokens and auth-disabled mode cannot select an account.

To configure explicit access, set the service environment variable `SP_SWARM_BOARD_ACCOUNTS` to a JSON object mapping lowercase verified e-mail addresses to existing, individually scoped PlainBoard usernames. This replaces the entire default mapping. An empty object disables this source for everyone. Use the existing bridge's account provisioning process. Do not put credentials in the mapping. A missing account or denied session never falls back to another user.

Optionally set `SP_SWARM_BOARD_TEAMS` to a JSON object mapping project ID strings to existing organisation team keys. Only visible team labels are added. This metadata grants no access to projects. An unlinked project remains unassigned.

## Reading the results

Each group represents one active ticket or a ticket that needs a decision. Active project runs without a ticket share a project-level group. The adapter requests up to 200 active runs per project, the current upstream limit. An embedded OpenCode turn appears as its PlainBoard worker. A ticket can need a person even when zero workers are active. A waiting state takes precedence over the group's active state. The individual workers retain their current states.

The displayed time is the observation time of the live API call. The API does not supply a tool call counter. Empty results mean no matching work in scope. Bridge failures should surface in the dashboard's unavailable sources. Access is tested with isolated fixtures through `./scripts/test.sh tests/test_swarm_board.py`.
