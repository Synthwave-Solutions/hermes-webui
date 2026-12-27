# Private Pixel activity projection

The local owner-authorized Pixel feed polls `/health` with the private device
credential in `X-SynthPulse-Activity`. Only loopback requests with that credential
receive `pixel_activity`. Ordinary health responses are unchanged. The widget
service exposes the projected object at `/v1/activity` with its existing bearer
and tailnet checks. Both responses use the schema below:

`{schema_version:1, generated_at:<Unix seconds>, activity:{state, updated_at,
expires_at, source, event_id}}`.

This describes this Hermes WebUI process, not the entire MSP fleet. The active
run registry owns run liveness. A stream event-name-only observer refines recent
reasoning to `thinking`, tool/response activity to `working`, and errors to
`error` for at most ten seconds. Reasoning evidence older than 15 seconds falls
back to `working` while the run is still active. Finished/cancelled runs are idle.
The optional live voice controller registry takes precedence: audio playback is
speaking, user speech is listening, response/awaiting-turn is thinking, and the
connected waiting state is listening. Closed controllers are ignored.

For pending decisions the private feed can include a session link. Set
`SYNTHPULSE_WIDGET_ORIGIN` to the trusted WebUI base URL for absolute links.
Otherwise the link is relative to the site root.

No prompt, reasoning content, transcript, tool arguments, actor IDs,
audio or credentials are returned. The per-stream event cache is bounded to 512
entries and pruned after completion and age; it is not a durable event log.
Expiry is 15 seconds. Lock contention, failed collection, unsupported or stale
projections become `unknown`, never fabricated idle/working. Phone consumers
must stop showing active states after expiry. This feed does not grant remote
control, capture calls, or change any existing stream/journal semantics.

Validation: `./scripts/test.sh tests/test_pixel_activity_private.py
 tests/test_run_lifecycle_health.py tests/test_realtime_voice_runtime.py -q`.
