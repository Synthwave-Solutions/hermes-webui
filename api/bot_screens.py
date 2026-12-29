"""Authenticated, profile-scoped Bot Screens; no public RFB port.

The existing engine owns desktops and the durable human lease. This adapter
owns WebUI authorization, confirmation challenges, audit and WebSocket lifetime.
Only an explicitly shared, live team lease allows additional authenticated viewers.
"""
from contextlib import contextmanager
import hashlib
import json
import secrets
import socket
import select
import threading
import time
from urllib.parse import parse_qs, urlsplit

from api import auth, screen_team as team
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
            "Do not claim the screen is running or controllable unless verified. "
            "If a tool reports human_has_control, include the link and say they can choose "
            "Teruggeven (Hand back) there, even when the screen is off. Never hand back control yourself.")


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


def _team_enabled(bot):
    # Explicitly opt other profiles in via their existing screen policy.
    row = _policy().get(bot, {})
    return isinstance(row, dict) and row.get('collaboration', bot == 'default') is True


def _generation(home):
    try:
        info = (home / 'bot-desktop' / 'rfb.sock').stat()
        return (info.st_dev, info.st_ino, info.st_ctime_ns)
    except OSError:
        return None


def _snapshot(home, viewer, rights, bot):
    with _screen_lock(home):
        return _locked_snapshot(home, viewer, rights, bot)


def _locked_snapshot(home, viewer, rights, bot):
    with _runtime(home) as (runtime, leases):
        st = runtime.status().as_dict()
        lease = leases.get(profile_key=str(home))
    room = team.room(home)
    generation = _generation(home) if _team_enabled(bot) else None
    room.expire()
    shared = bool(generation and st.get('running') and room.shared(lease) and room.generation == generation)
    mine = room.owner == viewer if shared else lease.holder == 'human' and lease.viewer_id == viewer
    return {'running': bool(st.get('running')), 'supported': bool(st.get('supported')),
            'missing': st.get('missing', st.get('missing_binaries', [])),
            'can_start': bool(st.get('installed')) and not st.get('blocker'),
            'start_blocked_reason': st.get('blocker'),
            'holder': lease.holder, 'mine': mine and rights['control'],
            'epoch': lease.epoch, 'collaboration': bool(generation),
            'protected': lease.reason == team.PRIVATE,
            'orphan': room.can_retire(lease, shared),
            'team_lease': lease.reason in (team.PRIVATE, team.SHARED),
            'team': room.status(viewer) if shared else None,
            'private': not shared and not _may_watch(lease, viewer), 'rights': rights}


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
        if lease.reason == team.SHARED:
            with _screen_lock(home):
                room = team.room(home)
                owner = room.peers.get(room.owner) if room.shared(lease) else None
                return {**row, 'state': 'human', 'by': owner.name if owner else '',
                        'mine': bool(owner and owner.email == email)}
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
        return j(handler, _snapshot(home, viewer, rights, bot), extra_headers={'Cache-Control': 'no-store'})
    except ScreenError as exc:
        return j(handler, {'error': exc.code}, status=exc.status, extra_headers={'Cache-Control': 'no-store'})


def handle_post(handler, body):
    try:
        if not isinstance(body, dict) or set(body) - {'bot', 'tab', 'action', 'challenge', 'operation', 'epoch', 'request'}:
            raise ScreenError('invalid_request', 422)
        bot, action = body.get('bot'), body.get('action')
        if not isinstance(action, str) or (action not in team.ACTIONS and action not in ('start', 'stop', 'confirm', 'takeover', 'release', 'recover')):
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
            room = team.room(home)
            if action in ('release', 'recover', 'stop', 'takeover') and body.get('epoch', lease.epoch) != lease.epoch:
                raise ScreenError('team_changed', 409)
            if action in team.ACTIONS:
                if not _team_enabled(bot):
                    raise ScreenError('screen_forbidden')
                if not runtime.status().running:
                    raise ScreenError('screen_stopped', 409)
                room.change(action, viewer, body, lease, leases, home, _generation(home), ScreenError)
                _audit(email, bot, action)
                owner = room.peers.get(room.owner)
                with _LOCK:
                    _HOLDERS[str(home)] = (room.key, owner.name) if owner else (viewer, email)
            elif action == 'start':
                _audit(email, bot, action)
                runtime.start()
            elif action == 'takeover':
                if not runtime.status().running:
                    raise ScreenError('screen_stopped', 409)
                if lease.holder == 'human':
                    raise ScreenError('another_controller', 409)
                _audit(email, bot, action)
                private = leases.acquire(viewer, profile_key=str(home), reason='SynthPulse private takeover')
                room.barrier = private.epoch
                with _LOCK:
                    _HOLDERS[str(home)] = (viewer, email)
            elif action == 'release':
                if lease.holder == 'human' and lease.viewer_id != viewer:
                    raise ScreenError('another_controller', 409)
                _audit(email, bot, action)
                if viewer in room.peers:
                    room.peers[viewer].release()
                leases.release(viewer, profile_key=str(home))
            elif action == 'recover':
                if lease.reason in (team.SHARED, team.PRIVATE) and runtime.status().running:
                    active = room.shared(lease) and room.generation == _generation(home)
                    if body.get('epoch') != lease.epoch or not room.can_retire(lease, active):
                        raise ScreenError('hand_back_first', 409)
                    # Orphaned sessions are retired without re-exposing their contents.
                    _audit(email, bot, 'retire')
                    runtime.stop()
                    if runtime.status().running or _generation(home):
                        raise ScreenError('screen_unavailable', 503)
                _audit(email, bot, action)
                if lease.holder == 'human' and lease.viewer_id:
                    leases.release(lease.viewer_id, profile_key=str(home))
            elif action == 'stop':
                if lease.holder == 'human':
                    raise ScreenError('hand_back_first', 409)
                _audit(email, bot, action)
                runtime.stop()
        return j(handler, _snapshot(home, viewer, rights, bot), extra_headers={'Cache-Control': 'no-store'})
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
    modern = query.get('team') == ['1'] and _team_enabled(bot)
    room = team.room(home)
    generation = _generation(home)
    def sharing(current):
        return (modern and generation and room.generation == generation and
                room.shared(current) and generation == _generation(home) and _team_enabled(bot))

    with _screen_lock(home), _runtime(home) as (runtime, leases):
        initial = leases.get(profile_key=str(home))
        if not (_may_watch(initial, viewer) or sharing(initial)):
            raise ScreenError('screen_private')
        if not runtime.status().running:
            raise ScreenError('screen_stopped', 409)
    if not _STREAMS.acquire(blocking=False):
        raise ScreenError('busy', 429)
    lock = _screen_lock(home)
    ws = endpoint = relay = peer = None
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
            current_rights = _rights(email, bot, identity)
            if not current_rights['view'] or initial.epoch < room.barrier:
                return False
            if peer and room.peers.get(viewer) is not peer:
                return False
            current = leases.get(profile_key=str(home))
            if not current_rights['control'] and (current.viewer_id == viewer or
                                                 (room.shared(current) and room.owner == viewer)):
                return False
            return _may_watch(current, viewer) or sharing(current)

        def authorized():
            identity = auth.get_session_identity(cookie)
            return bool(identity and identity.get('email', '').strip().lower() == email
                        and _rights(email, bot, identity)['control'])

        def can_input():
            current = leases.get(profile_key=str(home))
            if initial.epoch != current.epoch or not authorized():
                return False
            if sharing(current):
                return room.owner == viewer and room.peers.get(viewer) is peer
            return current.holder == 'human' and current.viewer_id == viewer

        def write(data):
            if endpoint:
                endpoint.sendall(data)
            else:
                writer.write(data)
                writer.flush()

        rfb_filter = team.input_filter(RfbClientFilter, can_input, write,
                                       lambda: room.shared(leases.get(profile_key=str(home))))
        if modern and generation:
            with lock:
                if generation != _generation(home):
                    return True
                previous = room.peers.get(viewer)
                if previous and previous.epoch == initial.epoch and (
                        room.owner == viewer or initial.viewer_id == viewer):
                    # Do not let a duplicated tab displace the active connection.
                    return True
                name = email.partition('@')[0][:32]
                peer = team.Peer(name, authorized, initial.epoch, rfb_filter.neutralize)
                peer.email = email
                if not room.owner or viewer != room.owner or authorized():
                    used = {p.slot for p in room.peers.values()}
                    peer.slot = previous.slot if previous else next(i for i in range(8) if i not in used)
                    if initial.viewer_id == viewer:
                        room.orphan = None
                    room.expire()
                    room.peers[viewer] = peer
                else:
                    return True
        def upstream():
            last, sent = None, 0
            try:
                while not stop.is_set():
                    if peer and room.key and time.monotonic() - sent >= 0.065:
                        sent = time.monotonic()
                        with lock:
                            current = leases.get(profile_key=str(home))
                            if sharing(current):
                                positions = (current.epoch, room.positions(viewer))
                                if positions != last:
                                    if not valid():
                                        break
                                    ws.send(json.dumps(positions))
                                    last = positions
                    if not select.select([reader], [], [], 0.067 if peer and room.key else 0.25)[0]:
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
            if peer and isinstance(data, str):
                with lock:
                    if valid() and sharing(leases.get(profile_key=str(home))):
                        room.point(peer, data)
                continue
            if not isinstance(data, bytes):
                break
            with lock:
                if not valid():
                    break
                permitted = rfb_filter.feed(data)
                if permitted:
                    write(permitted)
    except ScreenError:
        raise
    except Exception:
        if ws is None:
            return j(handler, {'error': 'screen_unavailable'}, status=503)
    finally:
        stop.set()
        if peer:
            with lock:
                if room.peers.get(viewer) is peer:
                    try:
                        current = leases.get(profile_key=str(home))
                        if current.epoch == initial.epoch and (current.viewer_id == viewer or
                                                              (room.owner == viewer and room.shared(current))):
                            peer.release()
                    except OSError:
                        pass
                    room.leave(viewer, peer)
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
