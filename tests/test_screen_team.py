import pytest
import time
from api import screen_team as team
from tests.test_bot_screens import setup, get, post, challenge
from api import bot_screens as screens


@pytest.fixture(autouse=True)
def pilot(setup):
    setup[1]['profiles']['one']['collaboration'] = True


def test_team_requires_connected_operator(setup):
    assert post('share', epoch=0).status == 409
    assert not get().body['private']

@pytest.fixture
def live(setup):
    state, cfg, homes, leases = setup
    home = homes['one']
    path = home / 'bot-desktop' / 'rfb.sock'
    path.parent.mkdir(exist_ok=True)
    path.touch()
    room = team.room(home)
    def enter(name):
        state.email = name + '@example.test'
        state.cookie = 'cookie-' + name
        viewer = screens._viewer(state.cookie, 'one', 'tab-1234567890123456')
        room.peers.setdefault(viewer, team.Peer(name, lambda: name != 'watch', 0, lambda: None))
        return viewer
    owner = enter('admin')
    assert post('share', epoch=0).status == 200
    yield enter, room, owner, home, leases
    team.ROOMS.pop(str(home), None)


def test_one_driver_and_private_boundary(live):
    enter, room, owner, home, leases = live
    assert get().body['mine']
    assert leases.human_holds(str(home))
    enter('watch')
    assert not get().body['private']
    assert post('request', epoch=1).status == 403
    target = enter('driver')
    assert post('request', epoch=1).status == 200
    assert get().body['team']['pending']['token'] is None
    assert post('request', epoch=1).status == 409
    enter('admin')
    token = get().body['team']['pending']['token']
    assert post('accept', epoch=1, request='wrong').status == 409
    assert not post('accept', epoch=1, request=token).body['mine']
    assert room.owner == target
    assert post('accept', epoch=1, request=token).status == 409
    assert post('handback', epoch=2).status == 409
    assert post('recover', challenge=challenge('recover')).status == 409
    enter('driver')
    assert post('shield', epoch=2).body['protected']
    enter('admin')
    assert get().body['private'] and not get().body['team']
    assert post('recover', challenge=challenge('recover')).status == 409
    assert post('share', epoch=3).status == 409
    enter('driver')
    assert post('resume', epoch=3).body['mine']
    assert post('handback', epoch=4).body['holder'] == 'agent'


def test_disconnect_timeout_keeps_agent_paused(live, monkeypatch):
    enter, room, owner, home, leases = live
    room.leave(owner, room.peers[owner])
    enter('driver')
    assert post('request', epoch=1).status == 409
    monkeypatch.setattr(time, 'monotonic', lambda: room.until + 1)
    assert get().body['team']['free']
    assert leases.human_holds(str(home))
    assert post('request', epoch=1).body['mine']


def test_request_expiry_revocation_and_decline(live):
    enter, room, owner, home, leases = live
    driver = enter('driver')
    post('request', epoch=1)
    enter('admin')
    token = room.pending[1]
    room.peers[driver].authorized = lambda: False
    assert post('accept', epoch=1, request=token).status == 409
    assert post('decline', epoch=1, request=token).status == 200
    enter('driver')
    post('request', epoch=1)
    room.pending = (driver, 'expired', 0)
    enter('admin')
    assert post('accept', epoch=1, request='expired').status == 409
    assert room.owner == owner


def test_replaced_desktop_or_lost_state_never_shares(live):
    enter, room, owner, home, leases = live
    enter('watch')
    path = home / 'bot-desktop' / 'rfb.sock'
    path.rename(path.with_suffix('.old'))
    path.touch()
    assert get().body['private']
    team.ROOMS.clear()
    assert get().body['private']
    assert leases.human_holds(str(home))


def test_external_private_change_is_authoritative(live):
    enter, room, owner, home, leases = live
    leases.acquire('other', profile_key=str(home))
    assert get().body['private']
    assert post('handback', epoch=1).status == 409
    assert leases.get(str(home)).viewer_id == 'other'


def test_pointer_validation_and_expiry(live):
    enter, room, owner, *_ = live
    peer = room.peers[owner]
    for msg in ['[]', 'not json', '[1,1,2]', '[0,0,0]', '[1,NaN,0]']:
        room.point(peer, msg)
        assert not room.positions('watch')
    room.point(peer, '[1,0.2,0.25]')
    assert room.positions('watch') == {peer.id:(.2,.25)}
    assert not room.positions(owner)
    peer.stamp -= 3
    assert not room.positions('watch')


def test_fragmented_input_resets_held_keys_and_buttons(setup):
    from tools.bot_desktop.rfb_filter import RfbClientFilter
    output = []
    filt = team.input_filter(RfbClientFilter, lambda:True, output.append, lambda:True)
    filt.feed(bytes(14))
    key = bytes([4,1,0,0,0,0,0,65])
    mouse = bytes([5,1,0,4,0,9])
    clip = bytes([6,0,0,0,0,0,0,1,65])
    assert not filt.feed(key[:3])
    assert filt.feed(key[3:] + mouse + clip) == key + mouse
    filt.neutralize()
    assert output == [mouse[:1]+b'\0'+mouse[2:]+key[:1]+b'\0'+key[2:]]
    filt.neutralize()
    assert len(output) == 1


def test_pilot_disabled_leaves_private_controls(setup):
    setup[1]['profiles']['one']['collaboration'] = False
    assert post('share', epoch=0).status == 403
    assert post('takeover', challenge=challenge()).body['mine']


def test_orphan_timer_does_not_expose_private_session(live, monkeypatch):
    enter, room, owner, home, leases = live
    post('shield', epoch=1)
    enter('driver')
    assert not get().body['orphan']
    room.leave(owner, room.peers[owner])
    assert not get().body['orphan']
    deadline = room.orphan[1]
    monkeypatch.setattr(time, 'monotonic', lambda: deadline + 1)
    assert get().body['orphan'] and get().body['private']
    assert leases.human_holds(str(home))


def test_replayed_transfer_never_grants_twice(live):
    enter, room, owner, home, leases = live
    enter('driver')
    post('request', epoch=1)
    enter('admin')
    token = room.pending[1]
    results = [post('accept', epoch=1, request=token).status for _ in range(100)]
    assert results == [200] + [409]*99
    assert leases.get(str(home)).epoch == 2


def test_actions_on_another_generation_are_refused(live):
    enter, room, owner, home, leases = live
    old = home / 'bot-desktop' / 'rfb.sock'
    old.rename(old.with_suffix('.retired'))
    old.touch()
    assert post('handback', epoch=1).status == 409
    assert leases.human_holds(str(home))


def test_legacy_recovery_cannot_retire_a_live_team(live):
    enter, room, owner, home, leases = live
    assert post('recover', epoch=1, challenge=challenge('recover')).status == 409
    assert get().body['mine']
    assert leases.human_holds(str(home))
