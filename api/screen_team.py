"""Ephemeral team state. Call only under the profile's screen lock.

A room never grants access by itself. Sharing requires the exact durable
human lease and desktop generation that opened it. Lost state fails private.
"""
from dataclasses import dataclass, field
import json
import secrets
import time
from typing import Callable

SHARED = 'SynthPulse team session'
PRIVATE = 'SynthPulse protected session'
ACTIONS = {'share', 'request', 'accept', 'decline', 'shield', 'handback', 'resume'}
ROOMS = {}


@dataclass
class Peer:
    name: str
    authorized: Callable[[], bool]
    epoch: int
    release: Callable[[], None]
    id: str = field(default_factory=lambda: secrets.token_hex(6))
    email: str = ''
    slot: int = 0
    pointer: tuple = ()
    stamp: float = 0


class Room:
    def __init__(self):
        self.peers = {}
        self.orphan = None
        self.key = self.owner = self.pending = self.generation = None
        self.epoch = self.until = self.barrier = 0

    def can_retire(self, lease, shared):
        if (lease.holder != 'human' or lease.reason not in (PRIVATE, SHARED) or
                shared or lease.viewer_id in self.peers):
            self.orphan = None
            return False
        if not self.orphan or self.orphan[0] != lease.epoch:
            self.orphan = (lease.epoch, time.monotonic() + 300)
        return time.monotonic() >= self.orphan[1]

    def shared(self, lease):
        return bool(self.key and lease.holder == 'human' and
                    (lease.viewer_id, lease.epoch) == (self.key, self.epoch))

    def leave(self, viewer, peer):
        if self.peers.get(viewer) is not peer:
            return
        del self.peers[viewer]
        if viewer == self.owner:
            self.until = time.monotonic() + 30
            self.pending = None
        elif self.pending and self.pending[0] == viewer:
            self.pending = None

    def expire(self):
        now = time.monotonic()
        if self.pending and self.pending[2] <= now:
            self.pending = None
        if self.owner and self.owner not in self.peers and now >= self.until:
            self.owner = self.pending = None

    def status(self, viewer):
        self.expire()
        people = [{'id': p.id, 'name': p.name, 'slot': p.slot, 'me': who == viewer,
                   'driver': who == self.owner} for who, p in self.peers.items()]
        request = None
        if self.pending:
            who, token, _ = self.pending
            request = {'name': self.peers[who].name, 'mine': who == viewer,
                       'token': token if viewer == self.owner else None}
        return {'people': people, 'pending': request, 'free': self.owner is None,
                'away': bool(self.owner and self.owner not in self.peers)}

    def point(self, peer, data):
        now = time.monotonic()
        if len(data) > 128 or now - peer.stamp < 1 / 15:
            return
        try:
            epoch, x, y = json.loads(data)
        except (ValueError, TypeError):
            return
        if type(epoch) is not int or epoch != self.epoch or not all(type(v) in (float, int) and 0 <= v <= 1 for v in (x, y)):
            return
        peer.pointer, peer.stamp = (x, y), now

    def positions(self, viewer):
        cutoff = time.monotonic() - 2
        return {p.id: p.pointer for who, p in self.peers.items()
                if who != viewer and p.pointer and p.stamp > cutoff}

    def change(self, action, viewer, body, lease, leases, home, generation, error):
        self.expire()
        def require(ok, code='team_changed'):
            if not ok:
                raise error(code, 409)

        require(type(body.get('epoch')) is int and body['epoch'] == lease.epoch)
        require(generation and viewer in self.peers and self.peers[viewer].authorized())
        target = viewer
        if action == 'share':
            require(lease.holder == 'agent')
        elif action == 'resume':
            require(lease.holder == 'human' and lease.viewer_id == viewer and lease.reason == PRIVATE)
        else:
            require(self.shared(lease) and generation == self.generation)
            if action == 'request':
                require(not self.pending and viewer != self.owner, 'request_busy')
                if self.owner:
                    require(self.owner in self.peers, 'driver_away')
                    self.pending = (viewer, secrets.token_hex(12), time.monotonic() + 20)
                    return
            else:
                require(viewer == self.owner)
                if action in ('accept', 'decline'):
                    require(self.pending and self.pending[1] == body.get('request'))
                    if action == 'decline':
                        self.pending = None
                        return
                    target = self.pending[0]
                    require(target in self.peers and self.peers[target].authorized())
        key = secrets.token_hex(32)
        def swap(current):
            require((current.epoch, current.viewer_id, current.holder) ==
                    (lease.epoch, lease.viewer_id, lease.holder))
            if self.shared(current) and self.owner in self.peers:
                self.peers[self.owner].release()
            if action == 'resume':
                self.peers[viewer].release()
            current.since = time.time()
            if action == 'handback':
                current.holder, current.viewer_id, current.reason = 'agent', None, ''
            else:
                current.holder = 'human'
                current.viewer_id = viewer if action == 'shield' else key
                current.reason = PRIVATE if action == 'shield' else SHARED
            return True

        # Use the engine file lock and notifications, including across processes.
        result = leases._transition(str(home), swap)
        self.pending = None
        self.orphan = None
        self.epoch = result.epoch
        if action == 'shield':
            self.barrier = self.epoch
        self.generation = generation
        self.key = key if result.reason == SHARED else None
        self.owner = target if self.key else None
        self.until = time.monotonic() + 30
        for peer in self.peers.values():
            peer.pointer = ()


def room(home):
    return ROOMS.setdefault(str(home), Room())


def input_filter(base, allowed, write, restricted):
    """Reuse the engine's framing. Neutralize held keys/buttons before a transfer."""
    class TeamFilter(base):
        def __init__(self):
            super().__init__(self.permit)
            self.keys = {}
            self.mouse = b''
            self.message = None

        def _message_length(self):
            length = super()._message_length()
            if length and len(self._buf) >= length:
                self.message = bytes(self._buf[:min(length, 12)])
            return length

        def permit(self):
            m = self.message
            if not m or not allowed() or (restricted() and m[0] in (6, 251)):
                return False
            if m[0] in (4, 255):
                idx = 1 if m[0] == 4 else 3
                up = m[:idx] + b'\0' + m[idx+1:]
                if m[idx]:
                    self.keys[up] = None
                else:
                    self.keys.pop(up, None)
            elif m[0] == 5:
                self.mouse = m[:1] + b'\0' + m[2:] if m[1] else b''
            return True

        def neutralize(self):
            data = self.mouse + b''.join(self.keys)
            if data:
                write(data)
                self.keys.clear()
                self.mouse = b''
    return TeamFilter()
