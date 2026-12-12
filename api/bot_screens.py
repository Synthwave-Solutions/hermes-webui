"""Authenticated, profile-scoped Bot Screens; no public RFB port.

The existing engine owns desktops and the durable human lease. This adapter
owns WebUI authorization, confirmation challenges, audit and WebSocket lifetime.
A human lease hides frames from all other viewers, including after link loss.
"""
from contextlib import contextmanager
import hashlib
import secrets
import socket
import select
import threading
import time
from urllib.parse import parse_qs, urlsplit

from api import auth
from api.governance import loader
from api.governance.audit import append_audit_event
from api.helpers import j

_LOCK = threading.RLock()
_CHALLENGES = {}
_SCREEN_LOCKS = {}
_STREAMS = threading.BoundedSemaphore(8)
# Who took over a screen through this server: str(home) -> (viewer id, email),
# only to name the person on the status line. After a restart it is unknown.
_HOLDERS = {}


class ScreenError(Exception):
    def __init__(self, code, status=403):
        self.code, self.status = code, status


def _identity(handler):
    cookie = auth.parse_cookie(handler)
    identity = auth.get_session_identity(cookie or '')
    email = (identity or {}).get('email', '').strip().lower()
    if not email:
        raise ScreenError('sign_in_required', 401)
    return email, cookie, identity


def _policy():
    try:
        config = loader.get_policy().raw.get('bot_screens', {})
        if config.get('enabled') is not True:
            raise ScreenError('screens_disabled')
        profiles = config.get('profiles', {})
        if not isinstance(profiles, dict):
            raise ScreenError('screens_disabled')
        return profiles
    except ScreenError:
        raise
    except Exception:
        raise ScreenError('policy_unavailable', 503) from None


def screen_prompt(profile):
    """Only the server-selected execution profile may identify this turn's desktop."""
    from api.profiles import _PROFILE_ID_RE
    if not isinstance(profile, str) or not _PROFILE_ID_RE.fullmatch(profile):
        return ''
    try:
        _policy()
    except ScreenError:
        return ''
    return ("If the user wants to see your desktop or you need human interaction on "
            "your Bot Screen, include this exact Markdown link in your answer: "
            f"[Bot Screen](/static/bot-screens.html?bot={profile}). "
            "The chat opens it interactively. Never guess a screen from the user's name, "
            "another bot, the active account or a previous turn. Never link to a local port. "
            "Do not claim the screen is running or controllable unless verified.")


def _screen_names():
    names = dict.fromkeys(_policy())
    if getattr(loader.get_policy(), 'enabled', False):
        from api.profiles import list_profiles_api
        try:
            for row in list_profiles_api(fast=True, include_skill_counts=False):
                if row.get('name'):
                    names.setdefault(row['name'])
        except Exception:
            # Explicit operators can still recover their screen during catalog downtime.
            pass
    return names


def _can_chat(identity, bot):
    try:
        from api.group_chat import bot_allowed
        from api.profiles import _is_isolated_profile_mode, _isolated_profile_name
        if _is_isolated_profile_mode() and bot != _isolated_profile_name():
            return False
        return bool(getattr(loader.get_policy(), 'enabled', False) and bot_allowed(identity, bot))
    except Exception:
        return False


def _rights(email, bot, identity):
    row = _policy().get(bot, {})
    def member(key):
        values = row.get(key, []) if isinstance(row, dict) else []
        return isinstance(values, list) and email in values
    # Using this specific bot includes full desktop management. Additional
    # screen-only observers and operators retain their separate roles.
    admin = member('admins') or _can_chat(identity, bot)
    control = admin or member('controllers')
    view = control or member('viewers')
    return {'view': view, 'control': control, 'admin': admin}


def _home(bot):
    from api.bot_builder import _home as profile_home
    try:
        if not isinstance(bot, str) or not bot:
            raise ValueError()
        home = profile_home(bot)
        if not home.is_dir():
            raise ValueError()
        return home
    except Exception:
        raise ScreenError('unknown_bot', 404) from None


def _authorize(handler, bot, permission='view'):
    if not isinstance(bot, str) or not bot or len(bot) > 64:
        raise ScreenError('invalid_bot', 422)
    email, cookie, identity = _identity(handler)
    rights = _rights(email, bot, identity)
    if not rights[permission]:
        _audit(email, bot, 'denied')
        raise ScreenError('screen_forbidden')
    return email, cookie, rights, _home(bot)


@contextmanager
def _runtime(home):
    from api.routes import _ensure_agent_cron_import_path
    _ensure_agent_cron_import_path()
    from hermes_constants import set_hermes_home_override, reset_hermes_home_override
    from tools.bot_desktop import runtime, lease
    token = set_hermes_home_override(home)
    try:
        yield runtime, lease
    finally:
        reset_hermes_home_override(token)


def _viewer(cookie, bot, tab):
    # An untrusted tab name cannot claim another authenticated session's lease.
    if not isinstance(tab, str) or not 16 <= len(tab) <= 80 or not all(c.isalnum() or c in '-_' for c in tab):
        raise ScreenError('invalid_tab', 422)
    return hashlib.sha256((cookie + '\0' + bot + '\0' + tab).encode()).hexdigest()


def _audit(email, bot, action):
    append_audit_event('bot_screen_' + action, subject_email=email,
                       path='/api/bot-screen', mode='enforce', extra={'bot': bot})


def _may_watch(lease, viewer):
    return lease.holder == 'agent' or lease.viewer_id == viewer


def _snapshot(home, viewer, rights):
    with _runtime(home) as (runtime, leases):
        st = runtime.status().as_dict()
        lease = leases.get(profile_key=str(home))
    return {'running': bool(st.get('running')), 'supported': bool(st.get('supported')),
            'missing': st.get('missing', st.get('missing_binaries', [])),
            'can_start': bool(st.get('installed')) and not st.get('blocker'),
            'start_blocked_reason': st.get('blocker'),
            'holder': lease.holder, 'mine': lease.holder == 'human' and lease.viewer_id == viewer,
            'private': not _may_watch(lease, viewer), 'rights': rights}


def _screen_lock(home):
    with _LOCK:
        return _SCREEN_LOCKS.setdefault(str(home), threading.RLock())


def _confirm(key, challenge, action):
    with _LOCK:
        saved = _CHALLENGES.pop(key, None)
    if not saved or saved[1] < time.monotonic() or not isinstance(challenge, str) or not secrets.compare_digest(saved[0], challenge) or saved[2] != action:
        raise ScreenError('confirmation_required', 409)


_REASON_MAX = 200


def _status_row(email, bot, rights):
    """A compact, read-only screen state for one bot: ``none`` (no desktop
    yet), ``agent`` (the bot works), ``waiting`` (the agent holds the screen
    and asks a person to take over, with its reason) or ``human`` (a person
    holds it). An unreadable lease reads as ``human`` (the engine fails closed)."""
    home = _home(bot)
    row = {'bot': bot, 'rights': rights}
    if not (home / 'bot-desktop').is_dir():
        return {**row, 'state': 'none'}
    with _runtime(home) as (_runtime_mod, leases):
        lease = leases.get(profile_key=str(home))
    reason = ' '.join(str(lease.reason or '').split())[:_REASON_MAX]
    row['since'] = lease.since
    # help_since: set by the engine when the agent asks for help
    # (computer_use request_help); older engines do not write it.
    help_since = getattr(lease, 'help_since', None)
    help_since = float(help_since) if isinstance(help_since, (int, float)) and not isinstance(help_since, bool) and help_since > 0 else None
    if lease.holder == 'human':
        with _LOCK:
            holder = _HOLDERS.get(str(home))
        by = holder[1] if holder and holder[0] == lease.viewer_id else ''
        return {**row, 'state': 'human', 'by': by, 'mine': bool(by) and by == email}
    if reason or help_since:
        return {**row, 'state': 'waiting', 'reason': reason, 'help_since': help_since}
    return {**row, 'state': 'agent'}


def _status(handler, query):
    """GET /api/bot-screen/status[?bot=<id>]: screen states for the bots this
    viewer may watch. Nothing is started, taken or audited here."""
    email, _cookie, identity = _identity(handler)
    bot = query.get('bot', [''])[0]
    if bot and (not isinstance(bot, str) or len(bot) > 64):
        raise ScreenError('invalid_bot', 422)
    rows = []
    for name in ([bot] if bot else _screen_names()):
        rights = _rights(email, name, identity)
        if not rights['view']:
            if bot:
                raise ScreenError('screen_forbidden')
            continue
        try:
            rows.append(_status_row(email, name, rights))
        except ScreenError:
            if bot:
                raise
    return j(handler, {'screens': rows}, extra_headers={'Cache-Control': 'no-store'})


def handle_get(handler, parsed):
    try:
        query = parse_qs(parsed.query)
        if parsed.path == '/api/bot-screen/ws':
            return _stream(handler, query)
        if parsed.path == '/api/bot-screen/status':
            return _status(handler, query)
        if parsed.path != '/api/bot-screen':
            return False
        email, cookie, identity = _identity(handler)
        bot = query.get('bot', [''])[0]
        if not bot:
            rows = []
            for name in _screen_names():
                rights = _rights(email, name, identity)
                if rights['view']:
                    try:
                        _home(name)
                    except ScreenError:
                        continue
                    rows.append({'id': name, 'rights': rights})
            return j(handler, {'bots': rows, 'csrf': auth.csrf_token_for_session(cookie)}, extra_headers={'Cache-Control': 'no-store'})
        _, cookie, rights, home = _authorize(handler, bot)
        viewer = _viewer(cookie, bot, query.get('tab', [''])[0])
        return j(handler, _snapshot(home, viewer, rights), extra_headers={'Cache-Control': 'no-store'})
    except ScreenError as exc:
        return j(handler, {'error': exc.code}, status=exc.status, extra_headers={'Cache-Control': 'no-store'})


def handle_post(handler, body):
    try:
        if not isinstance(body, dict) or set(body) - {'bot', 'tab', 'action', 'challenge', 'operation'}:
            raise ScreenError('invalid_request', 422)
        bot, action = body.get('bot'), body.get('action')
        if action not in ('start', 'stop', 'confirm', 'takeover', 'release', 'recover'):
            raise ScreenError('invalid_action', 422)
        email, cookie, rights, home = _authorize(handler, bot, 'admin' if action in ('stop', 'recover') else 'control')
        viewer = _viewer(cookie, bot, body.get('tab'))
        if action == 'confirm':
            if body.get('operation') not in ('takeover', 'recover', 'stop'):
                raise ScreenError('invalid_action', 422)
            challenge = secrets.token_urlsafe(24)
            with _LOCK:
                for key, value in list(_CHALLENGES.items()):
                    if value[1] < time.monotonic():
                        _CHALLENGES.pop(key, None)
                if len(_CHALLENGES) >= 128:
                    raise ScreenError('busy', 429)
                _CHALLENGES[viewer] = (challenge, time.monotonic() + 60, body['operation'])
            return j(handler, {'challenge': challenge}, extra_headers={'Cache-Control': 'no-store'})
        if action in ('takeover', 'recover', 'stop'):
            _confirm(viewer, body.get('challenge'), action)
        with _screen_lock(home), _runtime(home) as (runtime, leases):
            _authorize(handler, bot, 'admin' if action in ('stop', 'recover') else 'control')
            lease = leases.get(profile_key=str(home))
            if action == 'start':
                _audit(email, bot, action)
                runtime.start()
            elif action == 'takeover':
                if not runtime.status().running:
                    raise ScreenError('screen_stopped', 409)
                if lease.holder == 'human' and lease.viewer_id != viewer:
                    raise ScreenError('another_controller', 409)
                _audit(email, bot, action)
                leases.acquire(viewer, profile_key=str(home), reason='SynthPulse private takeover')
                with _LOCK:
                    _HOLDERS[str(home)] = (viewer, email)
            elif action == 'release':
                if lease.holder == 'human' and lease.viewer_id != viewer:
                    raise ScreenError('another_controller', 409)
                _audit(email, bot, action)
                leases.release(viewer, profile_key=str(home))
            elif action == 'recover':
                _audit(email, bot, action)
                leases.release(profile_key=str(home))
            elif action == 'stop':
                if lease.holder == 'human':
                    raise ScreenError('hand_back_first', 409)
                _audit(email, bot, action)
                runtime.stop()
        return j(handler, _snapshot(home, viewer, rights), extra_headers={'Cache-Control': 'no-store'})
    except ScreenError as exc:
        return j(handler, {'error': exc.code}, status=exc.status)
    except Exception:
        return j(handler, {'error': 'screen_unavailable'}, status=503)


def _origin_allowed(handler):
    origin = urlsplit(handler.headers.get('Origin', ''))
    # Browser sockets always send Origin; forwarded headers are not authority.
    return origin.scheme in ('https', 'http') and origin.netloc == handler.headers.get('Host') and not origin.path and not origin.query and not origin.fragment


def _accept_websocket(handler):
    from websockets.server import ServerProtocol
    from websockets.sync.connection import Connection
    protocol = ServerProtocol(max_size=256 * 1024)
    raw = (handler.requestline + '\r\n' + str(handler.headers).replace('\n', '\r\n')).encode('latin1')
    protocol.receive_data(raw)
    events = protocol.events_received()
    if not events:
        raise ScreenError('invalid_websocket', 400)
    response = protocol.accept(events[0])
    if response.status_code != 101:
        raise ScreenError('invalid_websocket', 400)
    protocol.send_response(response)
    handler.wfile.flush()
    for data in protocol.data_to_send():
        handler.connection.sendall(data)
    handler.close_connection = True
    ws = Connection(handler.connection, protocol, close_timeout=1, ping_interval=2, ping_timeout=2, max_queue=8)
    handler.connection.settimeout(5)
    ws.start_keepalive()
    return ws


def _stream(handler, query):
    if not _origin_allowed(handler):
        raise ScreenError('origin_forbidden')
    bot = query.get('bot', [''])[0]
    email, cookie, rights, home = _authorize(handler, bot)
    viewer = _viewer(cookie, bot, query.get('tab', [''])[0])
    with _runtime(home) as (runtime, leases):
        if not _may_watch(leases.get(profile_key=str(home)), viewer):
            raise ScreenError('screen_private')
        if not runtime.status().running:
            raise ScreenError('screen_stopped', 409)
    if not _STREAMS.acquire(blocking=False):
        raise ScreenError('busy', 429)
    lock = _screen_lock(home)
    ws = endpoint = relay = None
    stop = threading.Event()
    pump = None
    try:
        with _runtime(home) as (runtime, leases):
            path = runtime.rfb_socket_path()
            if path:
                endpoint = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                endpoint.settimeout(3)
                endpoint.connect(str(path))
                reader = writer = endpoint
            else:
                relay = runtime.open_rfb_stream()
                reader, writer = relay.stdout, relay.stdin
        _audit(email, bot, 'open')
        ws = _accept_websocket(handler)
        from tools.bot_desktop.rfb_filter import RfbClientFilter
        def valid():
            # Checked at each frame/input: revocation/logout affects open sockets too.
            identity = auth.get_session_identity(cookie)
            if not identity or identity.get('email', '').strip().lower() != email:
                return False
            if not _rights(email, bot, identity)['view']:
                return False
            return _may_watch(leases.get(profile_key=str(home)), viewer)
        def can_input():
            identity = auth.get_session_identity(cookie)
            return bool(identity and identity.get('email', '').strip().lower() == email
                        and _rights(email, bot, identity)['control']
                        and leases.viewer_may_send_input(viewer, profile_key=str(home)))
        rfb_filter = RfbClientFilter(can_input)
        def upstream():
            try:
                while not stop.is_set():
                    if not select.select([reader], [], [], 0.25)[0]:
                        continue
                    data = endpoint.recv(65536) if endpoint else __import__('os').read(reader.fileno(), 65536)
                    if not data:
                        break
                    with lock:
                        if not valid():
                            break
                        ws.send(data)
            except Exception:
                pass
            finally:
                stop.set()
                ws.close(4003, 'screen access changed')
        pump = threading.Thread(target=upstream, daemon=True)
        pump.start()
        stamp = 0
        while not stop.is_set():
            with lock:
                if not valid():
                    break
            if time.monotonic() - stamp > 30:
                (home / 'bot-desktop' / 'activity').touch()
                stamp = time.monotonic()
            try:
                data = ws.recv(timeout=0.5)
            except TimeoutError:
                continue
            if not isinstance(data, bytes):
                break
            with lock:
                if not valid():
                    break
                permitted = rfb_filter.feed(data)
                if permitted:
                    if endpoint:
                        endpoint.sendall(permitted)
                    else:
                        writer.write(permitted)
                        writer.flush()
    except ScreenError:
        raise
    except Exception:
        if ws is None:
            return j(handler, {'error': 'screen_unavailable'}, status=503)
    finally:
        stop.set()
        if ws:
            ws.close()
        if endpoint:
            endpoint.close()
        if relay:
            try:
                relay.kill()
                relay.wait(timeout=3)
            except (OSError, __import__('subprocess').TimeoutExpired):
                pass
            finally:
                for pipe in (relay.stdin, relay.stdout):
                    if pipe:
                        pipe.close()
        if pump:
            pump.join(timeout=3)
        _STREAMS.release()
        _audit(email, bot, 'close')
        # Link loss or tab refresh retains human control; only explicit Hand back releases it.
    return True
