"""Private, content-free Pixel projection of this WebUI process only.

No prompt, reasoning text, tool arguments, session identifiers or audio leave
this module. Active runs own liveness; recent SSE types only refine the phase.
"""
import os
import hashlib
import hmac
import re
import sys
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()
_EVENTS = {}
_TOKEN_PATH = Path.home() / '.config/synthpulse-widgets/device-token'
_OWNER = 'michael@synthwave.solutions'
_ORIGIN = os.environ.get('SYNTHPULSE_WIDGET_ORIGIN', '').rstrip('/') + '/'
_SESSION_ID = re.compile(r'[A-Za-z0-9_-]{1,128}\Z')

_PHASES = {'reasoning': 'thinking', 'tool': 'working', 'tool_complete': 'working',
           'token': 'working', 'delta': 'working', 'error': 'error', 'apperror': 'error',
           'done': 'idle', 'cancel': 'idle'}


def observe(stream_id, event):
    """Called with event type only, never its content. Bounded and fail-soft."""
    state = _PHASES.get(event)
    if state is None:
        return
    now = time.time()
    with _LOCK:
        for key in list(_EVENTS):
            if now - _EVENTS[key][1] > 120:
                _EVENTS.pop(key, None)
        if len(_EVENTS) >= 512 and stream_id not in _EVENTS:
            _EVENTS.pop(next(iter(_EVENTS)), None)
        _EVENTS[stream_id] = (state, now)


def authorized(handler):
    """Extra health field is loopback-only and bearer protected."""
    try:
        if handler.client_address[0] not in ('127.0.0.1', '::1'):
            return False
        values = handler.headers.get_all('X-SynthPulse-Activity', [])
        token = _TOKEN_PATH.read_text().strip()
        return len(token) >= 40 and len(values) == 1 and hmac.compare_digest(values[0], token)
    except (OSError, AttributeError, TypeError):
        return False


def owner_runs(active):
    """Resolve authoritative session ownership; missing ownership is not ours."""
    from api.models import get_session
    result = {}
    for key, raw in active.items():
        sid = raw.get('session_id') if isinstance(raw, dict) else None
        if not isinstance(sid, str) or not _SESSION_ID.fullmatch(sid):
            continue
        try:
            session = get_session(sid, metadata_only=True)
            if str(getattr(session, 'owner_email', '') or '').strip().lower() == _OWNER:
                result[key] = raw
        except KeyError:
            continue
    return result


def pending_decisions(active):
    """Count actual blocked callbacks, never polling mirrors or governance history.

    Queue removal, event settlement, cancellation and timeout all immediately
    withdraw the projection. No approval queue is mutated by this read.
    """
    approvals = sys.modules.get('api.route_approvals')
    if approvals is None:
        return 0, ''
    if not approvals._lock.acquire(timeout=0.1):
        raise TimeoutError('approval state unavailable')
    try:
        sessions = sorted({raw['session_id'] for raw in active.values()})
        count, target = 0, ''
        for sid in sessions:
            for entry in approvals._gateway_queues.get(sid, ()):
                if (entry.event.is_set() or entry.result is not None
                        or entry.expired or entry.cancelled):
                    continue
                required = str(entry.data.get('required_approver') or '').strip().lower()
                if required and required != _OWNER:
                    continue
                count += 1
                if not target:
                    target = _ORIGIN + '?session=' + sid
        return count, target
    finally:
        approvals._lock.release()


def project(now=None):
    from api import config
    now = time.time() if now is None else now
    state, source, transition = 'unknown', 'hermes-runtime', 0
    if not config.ACTIVE_RUNS_LOCK.acquire(timeout=0.1):
        return envelope(state, source, transition, now)
    try:
        active = dict(config.ACTIVE_RUNS)
    finally:
        config.ACTIVE_RUNS_LOCK.release()
    try:
        active = owner_runs(active)
        pending_count, task_url = pending_decisions(active)
    except Exception:
        return envelope('unknown', source, 0, now)
    with _LOCK:
        events = dict(_EVENTS)
        for key in list(_EVENTS):
            if key not in active and now - _EVENTS[key][1] > 15:
                _EVENTS.pop(key, None)
    state = 'working' if active else 'idle'
    if active:
        latest = max((events.get(key, ('working', 0)) for key in active), key=lambda x: x[1])
        transition = latest[1]
        if latest[0] in ('thinking', 'error') and 0 <= now - latest[1] <= 15:
            state = latest[0]
    if pending_count:
        state = 'waiting'
    # The module is optional; do not import/initialize a voice runtime for polling.
    voice = sys.modules.get('api.realtime_voice_runtime')
    if voice is not None:
        if not voice._CALLS_LOCK.acquire(timeout=0.1):
            return envelope('unknown', 'hermes-voice', 0, now)
        try:
            calls = list(voice._CALLS.values())
        finally:
            voice._CALLS_LOCK.release()
        phases = []
        for call in calls:
            if not call.lock.acquire(timeout=0.1):
                return envelope('unknown', 'hermes-voice', 0, now)
            try:
                if getattr(call, 'actor', '') != _OWNER or call.closed.is_set():
                    continue
                if call.audio_playing:
                    phases.append('speaking')
                elif call.user_speaking:
                    phases.append('listening')
                elif call.response_active or call.awaiting_turn:
                    phases.append('thinking')
                elif call.state == 'listening':
                    phases.append('listening')
                else:
                    phases.append('unknown')
            finally:
                call.lock.release()
        for phase in ('speaking', 'thinking', 'listening', 'unknown'):
            if phase in phases:
                state, source = phase, 'hermes-voice'
                break
    result = envelope(state, source, transition, now)
    result['activity'].update(pending_count=pending_count, task_url=task_url)
    return result


def envelope(state, source, transition, now):
    event_id = hashlib.sha256(f'{state}:{source}:{transition}'.encode()).hexdigest()[:16]
    return {'schema_version': 1, 'generated_at': int(now), 'activity': {
        'state': state, 'updated_at': int(now), 'expires_at': int(now)+15,
        'source': source, 'event_id': event_id, 'pending_count': 0, 'task_url': ''}}
