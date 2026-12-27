# Chat metadata scan performance

Opening and polling a session checks its persisted metadata for newer messages
and activity scenes. Long compression summaries can make this prefix hundreds
of kilobytes. The shared scanner now uses the standard library JSON string
scanner instead of collecting each character in a Python list. Nested keys,
escaped quotes, Unicode escapes, and incomplete chunks remain handled.

This changes only the read path for sidebar/session metadata. Files remain the
authority; freshness comparisons, transcript loading, access checks, cache
ownership, and persistence are unchanged. No new cache or dependency is added.

A synthetic 600,078-character prefix containing a nested messages key and a
large escaped Unicode summary took a median 59.5 ms before and 1.8 ms after
(10 scans on the same host). These are scanner timings, not browser load times.

Validation uses `./scripts/test.sh` with `test_metadata_prefix_scanner.py`,
`test_session_cache_ownership.py`, `test_issue4842_cron_projection_perf.py`, and
`test_webui_state_db_reconciliation.py`. The escaped-key regression fails
before the change. Large metadata fixtures verify that nested messages and
escaped structural characters do not truncate metadata or include transcripts.

The neighboring `test_issue5854_anchor_scene_split.py` currently has ten failures
on both the unchanged baseline and this change: this branch lacks the scene
fingerprint/legacy-facts implementation those tests expect. Those pre-existing
failures are not fixed by this scanner optimization.

Activation requires restarting the WebUI process. Check `/health` and observed
session endpoint durations afterwards; measure under representative concurrent
agent activity before drawing conclusions about sustained browser performance.

The selected five-file suite reports 64 passing tests and six pre-existing
failures in `test_webui_state_db_reconciliation.py`; running that file against
the unchanged baseline reproduces the same six failures. They concern missing
state.db prefix-summary optimizations, not JSON string scanning. The fifth file,
`test_shared_conversation_identity.py`, covers the previously committed shared
conversation identity change included in this deployment.

## Personal sidebars during concurrent streams

A personal list filters native rows by owner, participation and shared project
membership before deciding whether to project CLI history. Standalone imports
have no owner or share. When a visible sidecar has import markers or an
unknown source, keep the full import reconciliation. Unscoped requests also
retain the full projection. The merged list and cached project membership
still undergo their usual access checks.

Two operations in live streams compete with sidebar requests for Python
execution time. Echo detection now checks the bounded suffix backwards once.
The throughput meter tracks rolling hourly extrema with two monotone queues.
Both changes preserve the stream format and leave saved conversations alone.

Run `./scripts/test.sh tests/test_personal_sidebar_projection.py tests/test_streaming_under_load.py tests/test_session_list_project_read_budget.py`.
Compare several cold and warm `GET /api/sessions` durations while chats are
active. For slow requests, inspect the time spent waiting for the cache,
rebuilding it, and reading CLI sessions separately.

## Database reads during CPU-intensive turns

When the same indexed SQLite query takes milliseconds in isolation and seconds
in the threaded WebUI, check thread contention under load. A busy Python
worker can delay a reader each time the SQLite driver releases the interpreter
lock between rows. Set `HERMES_WEBUI_THREAD_SWITCH_US=500` for the WebUI service
to test shorter waits. The optional interval accepts 250 to 5000 microseconds.
With the setting absent or invalid, the interpreter keeps its existing interval.
Short intervals can increase scheduling overhead. Check chat throughput and
request latency together. Remove the setting and restart at idle to revert.
